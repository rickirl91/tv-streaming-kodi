import json
import unittest
from src.petflix_config_manager.power_route import inspect, plan, restore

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

    def test_repair_and_restore(self):
        raw = json.dumps([dict(label='Switch user', path='ActivateWindow(1195)'), dict(label='Other', path='OtherAction')]).encode()
        old, new = plan(raw, 'Ricky')
        self.assertEqual(inspect(new), 'Direct selector')
        self.assertEqual(json.loads(raw)[1], json.loads(new)[1])
        self.assertEqual(restore(new, old, new, 'Ricky'), raw)

    def test_protected(self):
        for name in ('Cricky', 'Ross', 'Ria'):
            with self.assertRaises(ValueError):
                plan(self.menu('ActivateWindow(1195)'), name)

    def test_concurrent_edit(self):
        old, new = plan(self.menu('ActivateWindow(1195)'), 'Christine')
        with self.assertRaises(ValueError):
            restore(b'changed', old, new, 'Christine')

if __name__ == '__main__':
    unittest.main()
