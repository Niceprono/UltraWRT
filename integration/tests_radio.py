from pathlib import Path
import subprocess as sp, sys, tempfile

base = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path('.').resolve()
for candidate in (
    base / 'kernel-port/backport/drivers/misc/mediatek',
    base / 'port/backport/drivers/misc/mediatek',
    base / 'backport/drivers/misc/mediatek',
):
    if (candidate / 'ccci_util/ccci_private_log.c').is_file():
        root = candidate
        break
else:
    raise SystemExit(f'Sources CCCI introuvables sous {base} (appliquer UltraWRT-6.12.122.patch d’abord)')

def section(file, start, end):
 s=(root/file).read_text(encoding='utf-8')
 i=s.rindex(start)
 return s[i:s.index(end,i)]
copy=section('ccci_util/ccci_private_log.c','int ccci_event_log_cpy(', 'void ccci_log_init(')
msg=section('eccci/port/port_ipc.c','int send_new_time_to_md(', 'int ccci_get_emi_info(')
types=section('eccci/port_ipc.h','struct local_para {','struct ccci_emi_info {')
test=r'''
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#define __packed __attribute__((packed))
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(type,a,b) min((type)(a),(type)(b))
#define spin_lock_irqsave(lock,f) ((f)=0)
#define spin_unlock_irqrestore(lock,f) ((void)(f))
static struct {void *buffer;unsigned buf_size,data_size,write_pos;} ccci_event_buffer;
#define DEFINE_RAW_FLEX(type,name,member,n) union {type x;unsigned char bytes[sizeof(type)+(n)];} backing={0}; type *name=&backing.x
struct timeval {int64_t tv_sec; int tv_usec;};
static int64_t now;
#define do_gettimeofday(ptr) ((ptr)->tv_sec=now)
static struct {int tz_dsttime;} sys_tz;
#define CCCI_DEBUG_LOG(...) ((void)0)
#define CCCI_NORMAL_LOG(...) ((void)0)
#define CCCI_REPEAT_LOG(...) ((void)0)
enum {AP_MOD_CCCIIPC=1,MD_MOD_CCCIIPC,IPC_MSG_ID_CCCIIPC_CLIB_TIME_REQ};
''' +types+r'''
static int failure;
static int expected_zone;
static int port_ipc_kernel_write(int id, struct ipc_ilm *ipc) {
 assert(id==7 && ipc->peer_buff_ptr==NULL);
 assert(ipc->local_para_ptr->msg_len==20);
 assert(ipc->local_para_ptr->ref_count==0 && ipc->local_para_ptr->_stub==0);
 uint32_t words[4];memcpy(words,ipc->local_para_ptr->data,sizeof words);
 assert(words[0]==(uint32_t)now && words[1]==(uint32_t)((uint64_t)now>>32));
 assert(words[2]==(uint32_t)expected_zone && words[3]==(uint32_t)sys_tz.tz_dsttime);
 return failure?-1:0;
}
''' + msg + copy + r'''
int main(void){
 int total=0, clocks=0;
 for(unsigned cap=1;cap<=64;cap*=2){
  unsigned char src[64],guard[80];
  ccci_event_buffer.buffer=src;ccci_event_buffer.buf_size=cap;
  for(unsigned written=0;written<=3*cap;written++){
   if(written)src[(written-1)%cap]=(unsigned char)written;
   ccci_event_buffer.write_pos=written%cap;
   ccci_event_buffer.data_size=min(written,cap+1);
   for(int requested=-1;requested<=(int)cap+2;requested++){
    memset(guard,0xee,sizeof guard);
    int n=ccci_event_log_cpy((char*)guard+4,requested);
    unsigned count=written<cap?written:cap;
    assert(n==(requested<=0?0:min((int)count,requested)));
    for(int i=0;i<80;i++){
     unsigned char expected=i>=4 && i<4+n?(unsigned char)(written-count+1+i-4):0xee;
     assert(guard[i]==expected);
    }
    total++;
   }
  }
 }
 assert(ccci_event_log_cpy(NULL,1)==0);
 {
   unsigned char src[4096], guard[4120];
   int sizes[]={-1,0,1,511,512,1024,4094,4095,4096,4097,4100};
   ccci_event_buffer.buffer=src;
   ccci_event_buffer.buf_size=4096;
   for(unsigned j=0;j<4096;j++)src[j]=(unsigned char)((j*17+j/127)%241);
   for(unsigned pos=0;pos<4096;pos+=31){
     ccci_event_buffer.write_pos=pos;
     ccci_event_buffer.data_size=4097;
     for(unsigned k=0;k<sizeof(sizes)/sizeof(*sizes);k++){
       memset(guard,0xfe,sizeof guard);
       int n=ccci_event_log_cpy((char*)guard+8,sizes[k]);
       assert(n==(sizes[k]<0?0:min(sizes[k],4096)));
       for(int i=0;i<4120;i++)
         assert(guard[i]==(i>=8 && i<8+n ?src[(pos+i-8)%4096]:0xfe));
       total++;
     }
   }
   ccci_event_buffer.buffer=NULL;
   assert(ccci_event_log_cpy((char*)guard,4095)==0);
 }
 int64_t times[]={0,1,2147483647LL,2147483648LL,4294967295LL,4294967296LL,7258118400LL};
 for(unsigned j=0;j<sizeof(times)/sizeof(times[0]);j++)
 for(int z=-720;z<=840;z+=60)
 for(int dst=0;dst<=1;dst++)
 for(failure=0;failure<2;failure++){
  now=times[j];sys_tz.tz_dsttime=dst;expected_zone=z;
  assert(send_new_time_to_md(7,z)==(failure?-1:0));clocks++;
 }
 printf("Journal circulaire, %d cas conformes\nMessage horloge de 20 octets, %d cas conformes\n",total,clocks);
}
'''
with tempfile.TemporaryDirectory() as tmp:
 src = Path(tmp) / 'test-radio.c'
 exe = Path(tmp) / 'test-radio'
 src.write_text(test, encoding='utf-8')
 sp.run(['clang','-std=gnu2x','-Wall','-Werror','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(src),'-o',str(exe)],check=True)
 sp.run([str(exe)],check=True)
