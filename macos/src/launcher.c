#include <stdint.h>
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
extern int _NSGetExecutablePath(char *, uint32_t *);
int main(int argc,char **argv) {
    char bin[4096],root[4096],lib[4096],runtime[4096],app[4096];
    uint32_t count=sizeof(bin);
    if (_NSGetExecutablePath(bin,&count)||!strrchr(bin,'/')) return 2;
    *strrchr(bin,'/')=0;
    if (snprintf(root,sizeof root,"%s/../Resources/python",bin)>=sizeof root) return 3;
    snprintf(lib,sizeof lib,"%s/lib/libpython3.13.dylib",root);
    snprintf(runtime,sizeof runtime,"%s/bin/python3",root);
    snprintf(app,sizeof app,"%s/../Resources/desktop",bin);
    void *h=dlopen(lib,RTLD_NOW|RTLD_GLOBAL);
    if (!h) {fprintf(stderr,"%s\n",dlerror());return 4;}
    int (*run)(int,char**) = dlsym(h,"Py_BytesMain");
    wchar_t *(*decode)(const char*,size_t*)=dlsym(h,"Py_DecodeLocale");
    void (*home)(const wchar_t*)=dlsym(h,"Py_SetPythonHome");
    if(!run||!decode||!home)return 5;
    home(decode(root,NULL));
    char *args[]={runtime,"-I","-B","-c",
      "import sys,runpy,os; p=os.path.realpath(sys.argv.pop(1));sys.path.insert(0,p);runpy.run_path(os.path.join(p,'main.py'),run_name='__main__')",
      app,"--self-test",NULL};
    int test=argc>1 && !strcmp(argv[1],"--self-test");
    if(!test)args[6]=NULL;
    return run(test?7:6,args);
}
