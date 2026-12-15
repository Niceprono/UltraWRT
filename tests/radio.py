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
            for args, expected in [('test','=?'), ('read','?'), ('clear','=0'),
                                   ('4 0 0','=1,0,0,0,0'), ('4 262143 503','=1,0,0,262143,503'),
                                   ('5 3279165 1007','=1,1,0,3279165,1007')]:
                out = subprocess.check_output([exe,*args.split()],text=True)
                self.assertEqual(out.strip(), 'AT+GTCELLLOCK'+expected)
            for args in ('read extra','3 1 1','4 1 504','5 1 1008','4 262144 5',
                         '5 3279166 1','4 01 1','4 -2 1','4 10 0;AT','4 10 1 1','AT'):
                self.assertEqual(subprocess.run([exe,*args.split()]).returncode,2)


if __name__ == '__main__':
    unittest.main()
