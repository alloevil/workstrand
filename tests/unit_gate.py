"""Run one suite per process. Allow only explicitly optional tests to skip."""
import os
import sys
import unittest


def allowed():
    cases=set()
    if not os.getenv('TEST_PLUS'):
        cases.add('tests.test_upgrade.TestUpgrade.test_plus')
    if sys.platform!='linux':
        cases.update('tests.test_v15.Reasoning.'+n for n in ('test_hermit','test_qualified_restriction'))
    return cases


if __name__=='__main__':
    if not __debug__:
        sys.exit('Assertions disabled')
    suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    unexpected={t.id() for t,_ in result.skipped}-allowed()
    if unexpected or not result.wasSuccessful() or result.expectedFailures or result.testsRun<=len(result.skipped):
        sys.exit('Check failures or unexpected skips: '+str(unexpected))
