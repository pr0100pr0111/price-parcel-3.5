"""Test PID registration without changing the frozen measurement modules."""
import ast
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class MeasurementRegistryTests(unittest.TestCase):
    def function(self):
        source=Path(__file__).resolve().parents[1]/'experiments/ab_benchmark/parser_B/batch.py'
        tree=ast.parse(source.read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='register_measurement_pids')
        namespace={'os':os,'json':json,'Path':Path}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),namespace)
        return namespace['register_measurement_pids']

    def test_known_pool_and_service_pids_written_atomically(self):
        register=self.function()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'pids.json'
            with patch.dict(os.environ,{'PRICEPARCEL_PID_FILE':str(path)}):
                register(SimpleNamespace(_processes={1001:None,1002:None}))
            pids=json.loads(path.read_text())['pids']
            self.assertTrue({os.getpid(),1001,1002}.issubset(pids))
            self.assertFalse(path.with_suffix('.tmp').exists())

    def test_registration_is_opt_in(self):
        with patch.dict(os.environ,{},clear=True):
            self.function()()
