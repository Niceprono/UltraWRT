# SPDX-License-Identifier: GPL-2.0-only
"""Only run the command formatter. The production MIPC entrypoint is never called."""
from pathlib import Path
import subprocess
import tempfile
import unittest

mobile = Path(__file__).resolve().parents[1]/'integration/mobile'


class Formatter(unittest.TestCase):
    def test_grammar(self):
        c = r"""
#define main mipc_not_called
#include "ultra-cell.c"
#undef main
int main(int argc, char **argv) {
    char buf[64];
    if (!command(argc, argv, buf)) return 2;
    puts(buf);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'formatter'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I',mobile,
                            '-x','c','-','-o',exe,'-ldl'],input=c,text=True,check=True)
            for args, expected in [
                ('test', 'AT+EMMCHLCK=?'),
                ('read', 'AT+EMMCHLCK?'),
                ('clear', 'AT+EMMCHLCK=0'),
                ('4 0 0', 'AT+EMMCHLCK=1,7,0,0,0'),
                ('4 1850 235', 'AT+EMMCHLCK=1,7,0,1850,235'),
                ('4 262143 503', 'AT+EMMCHLCK=1,7,0,262143,503'),
                ('5 3279165 1007', 'AT+EMMCHLCK=1,11,0,3279165,1007'),
                ('gt-test', 'AT+GTCELLLOCK=?'),
                ('gt-read', 'AT+GTCELLLOCK?'),
                ('gt-clear', 'AT+GTCELLLOCK=0'),
                ('gt4 0 0', 'AT+GTCELLLOCK=1,0,0,0,0'),
                ('gt4 262143 503', 'AT+GTCELLLOCK=1,0,0,262143,503'),
                ('gt5 3279165 1007', 'AT+GTCELLLOCK=1,1,0,3279165,1007'),
                ('e5g-test', 'AT+E5GOPT=?'),
                ('e5g-read', 'AT+E5GOPT?'),
                ('e5g-set 1', 'AT+E5GOPT=1'),
                ('e5g-set 3', 'AT+E5GOPT=3'),
                ('e5g-set 5', 'AT+E5GOPT=5'),
                ('e5g-set 7', 'AT+E5GOPT=7'),
                ('ca-test', 'AT+ECASW=?'),
                ('ca-read', 'AT+ECASW?'),
                ('ca-set 0', 'AT+ECASW=0'),
                ('ca-set 1', 'AT+ECASW=1'),
                ('sms-count', 'AT+CPMS?'),
                ('sms-text', 'AT+CMGF=1'),
                ('sms-peek', 'AT+CMGL="ALL",1'),
                ('sms-list', 'AT+CMGL="ALL"'),
                ('sms-del 0', 'AT+CMGD=0'),
                ('sms-del 12', 'AT+CMGD=12'),
                ('sms-del 255', 'AT+CMGD=255'),
            ]:
                out = subprocess.check_output([exe, *args.split()], text=True)
                self.assertEqual(out.strip(), expected)
            for args in (
                'read extra', '3 1 1', '4 1 504', '5 1 1008', '4 262144 5',
                '5 3279166 1', '4 01 1', '4 -2 1', '4 10 0;AT', '4 10 1 1', 'AT',
                'gt4 1 504', 'gt5 1 1008', 'gt-clear extra',
                'e5g-set 0', 'e5g-set 2', 'e5g-set 9', 'e5g-read extra',
                'ca-set 2', 'ca-set -1', 'ca-read extra',
                'sms-del', 'sms-del 01', 'sms-del 256', 'sms-del 1,4', 'sms-del -1',
                'sms-list extra', 'sms-peek extra', 'sms-count extra',
            ):
                self.assertEqual(subprocess.run([exe, *args.split()]).returncode, 2)


if __name__ == '__main__':
    unittest.main()
