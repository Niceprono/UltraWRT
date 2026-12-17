/* SPDX-License-Identifier: GPL-2.0-only
 * MIPC transport adapted from dpusta/telstra-5g-modem-2 full/at/telstra-bands.c.
 * Supports native MediaTek T750 cell lock (AT+EMMCHLCK) and Fibocom fallback
 * (AT+GTCELLLOCK). Only called by local radio helpers holding cli.lock.
 */
#include <ctype.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (*init_f)(const char *);
typedef void (*deinit_f)(void);
typedef void *(*msg_init_f)(uint16_t, uint8_t);
typedef int (*add_tlv_f)(void *, uint16_t, uint16_t, const void *);
typedef void (*timeout_f)(uint32_t);
typedef void *(*sync_f)(void *);
typedef void *(*val_f)(void *, uint16_t, uint32_t *);
typedef void (*msg_deinit_f)(void *);

static int number(const char *s, unsigned max)
{
	if (!*s || strlen(s) > 7 || (s[0] == '0' && s[1])) return 0;
	for (const char *p = s; *p; ++p) if (*p < '0' || *p > '9') return 0;
	return strtoul(s, NULL, 10) <= max;
}

static int command(int argc, char **argv, char cmd[64])
{
	/* Native MediaTek T750 cell lock (AT+EMMCHLCK) */
	if (argc == 2 && !strcmp(argv[1], "test")) strcpy(cmd, "AT+EMMCHLCK=?");
	else if (argc == 2 && !strcmp(argv[1], "read")) strcpy(cmd, "AT+EMMCHLCK?");
	else if (argc == 2 && !strcmp(argv[1], "clear")) strcpy(cmd, "AT+EMMCHLCK=0");
	else if (argc == 4 && (!strcmp(argv[1], "4") || !strcmp(argv[1], "5"))) {
		int nr = argv[1][0] == '5';
		if (!number(argv[2], nr ? 3279165 : 262143) ||
		    !number(argv[3], nr ? 1007 : 503)) return 0;
		snprintf(cmd, 64, "AT+EMMCHLCK=1,%d,0,%s,%s", nr ? 11 : 7, argv[2], argv[3]);
	}
	/* Fibocom / GTCELLLOCK fallback for alternate T750 firmware variants */
	else if (argc == 2 && !strcmp(argv[1], "gt-test")) strcpy(cmd, "AT+GTCELLLOCK=?");
	else if (argc == 2 && !strcmp(argv[1], "gt-read")) strcpy(cmd, "AT+GTCELLLOCK?");
	else if (argc == 2 && !strcmp(argv[1], "gt-clear")) strcpy(cmd, "AT+GTCELLLOCK=0");
	else if (argc == 4 && (!strcmp(argv[1], "gt4") || !strcmp(argv[1], "gt5"))) {
		int nr = argv[1][2] == '5';
		if (!number(argv[2], nr ? 3279165 : 262143) ||
		    !number(argv[3], nr ? 1007 : 503)) return 0;
		snprintf(cmd, 64, "AT+GTCELLLOCK=1,%d,0,%s,%s", nr, argv[2], argv[3]);
	}
	/* Native MediaTek T750 5G SA/NSA option (AT+E5GOPT) and CA switch (AT+ECASW) */
	else if (argc == 2 && !strcmp(argv[1], "e5g-test")) strcpy(cmd, "AT+E5GOPT=?");
	else if (argc == 2 && !strcmp(argv[1], "e5g-read")) strcpy(cmd, "AT+E5GOPT?");
	else if (argc == 3 && !strcmp(argv[1], "e5g-set")) {
		if (strcmp(argv[2], "1") && strcmp(argv[2], "3") &&
		    strcmp(argv[2], "5") && strcmp(argv[2], "7")) return 0;
		snprintf(cmd, 64, "AT+E5GOPT=%s", argv[2]);
	}
	else if (argc == 2 && !strcmp(argv[1], "ca-test")) strcpy(cmd, "AT+ECASW=?");
	else if (argc == 2 && !strcmp(argv[1], "ca-read")) strcpy(cmd, "AT+ECASW?");
	else if (argc == 3 && !strcmp(argv[1], "ca-set")) {
		if (strcmp(argv[2], "0") && strcmp(argv[2], "1")) return 0;
		snprintf(cmd, 64, "AT+ECASW=%s", argv[2]);
	}
	/* Read-only SMS count/list and indexed delete via MIPC (never logged to disk) */
	else if (argc == 2 && !strcmp(argv[1], "sms-count")) strcpy(cmd, "AT+CPMS?");
	else if (argc == 2 && !strcmp(argv[1], "sms-text")) strcpy(cmd, "AT+CMGF=1");
	/* MediaTek mode 1 lists messages without marking them as read */
	else if (argc == 2 && !strcmp(argv[1], "sms-peek")) strcpy(cmd, "AT+CMGL=\"ALL\",1");
	else if (argc == 2 && !strcmp(argv[1], "sms-list")) strcpy(cmd, "AT+CMGL=\"ALL\"");
	else if (argc == 3 && !strcmp(argv[1], "sms-del")) {
		if (!number(argv[2], 255)) return 0;
		snprintf(cmd, 64, "AT+CMGD=%s", argv[2]);
	} else return 0;
	return 1;
}

int main(int argc, char **argv)
{
	char cmd[64];
	if (!command(argc, argv, cmd)) return 2;
	void *h = dlopen("/opt/telstra/lib/libmipc_msg.so", RTLD_NOW);
	if (!h) { fprintf(stderr, "cannot load MIPC library: %s\n", dlerror()); return 4; }
	init_f mi = (init_f)dlsym(h, "mipc_init"); deinit_f md = (deinit_f)dlsym(h, "mipc_deinit");
	msg_init_f mm = (msg_init_f)dlsym(h, "mipc_msg_init"); add_tlv_f at = (add_tlv_f)dlsym(h, "mipc_msg_add_tlv");
	timeout_f st = (timeout_f)dlsym(h, "mipc_msg_set_timeout_once"); sync_f sy = (sync_f)dlsym(h, "mipc_msg_sync_timeout");
	val_f gv = (val_f)dlsym(h, "mipc_msg_get_val_ptr"); msg_deinit_f mf = (msg_deinit_f)dlsym(h, "mipc_msg_deinit");
	if (!mi || !md || !mm || !at || !st || !sy || !gv || !mf) { fprintf(stderr, "MIPC library missing symbols\n"); return 4; }

	int r = mi("mipc_wan_cli");
	if (r) { fprintf(stderr, "MIPC init failed (%d)\n", r); return 5; }
	void *req = mm(3, 0x10), *cnf = NULL;
	if (!req) { md(); return 6; }
	if (at(req, 0x8100, (uint16_t)strlen(cmd), cmd)) { mf(req); md(); return 6; }
	st(10000);
	cnf = sy(req);
	int rc = 0;
	if (!cnf) {
		fprintf(stderr, "no reply from modem\n");
		rc = 7;
	} else {
		uint32_t *res = gv(cnf, 0, NULL);
		uint32_t len = 0;
		uint32_t max_len = (argc == 2 && (!strcmp(argv[1], "sms-list") || !strcmp(argv[1], "sms-peek"))) ? 16384 : 1024;
		const char *txt = gv(cnf, 0x8100, &len);
		len &= 0xffff;
		if (!res || *res || !txt || !len || len > max_len) rc = 8;
		if (!rc) { fwrite(txt, 1, len, stdout); if (!len || txt[len - 1] != '\n') putchar('\n'); }
		mf(cnf);
	}
	mf(req);
	md();
	return rc;
}
