import json
import unittest
from src.petflix_config_manager.power_route import inspect

class PowerRouteTests(unittest.TestCase):
    def menu(self, path, **extra):
        return json.dumps([dict(label='$LOCALIZE[31359]', path=path, **extra)]).encode()

    def test_direct(self):
        self.assertEqual(inspect(self.menu('RunScript(script.tvstreaming.switchselector)')), 'Direct selector')

    def test_cricky_only(self):
        self.assertEqual(inspect(self.menu('RunScript(script.tvstreaming.switchroute,power)')), 'Cricky-only launcher')

    def test_default(self):
        self.assertEqual(inspect(self.menu('ActivateWindow(1195)')), 'AF3 selector')

    def test_trial(self):
        self.assertEqual(inspect(self.menu('ActivateWindow(1196)')), 'Native trial: adult only')

    def test_disabled(self):
        self.assertTrue(inspect(self.menu('ActivateWindow(1195)', disabled=True)).startswith('HOLD'))

    def test_targeted(self):
        self.assertTrue(inspect(self.menu('ActivateWindow(1195)', target='other')).startswith('HOLD'))

    def test_unknown(self):
        self.assertTrue(inspect(self.menu('System.LogOff')).startswith('HOLD'))

    def test_duplicate(self):
        row = dict(label='Switch user', path='ActivateWindow(1195)')
        self.assertTrue(inspect(json.dumps([row,row]).encode()).startswith('HOLD'))

    def test_invalid(self):
        for raw in (b'bad', b'{}', b'[]', b'[null]'):
            self.assertTrue(inspect(raw).startswith('HOLD'))

if __name__ == '__main__':
    unittest.main()
