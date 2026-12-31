import sys, unittest, pathlib, json, time, os
from test_app import Tests

target = sys.argv[1] if len(sys.argv) > 1 else "all"
names = unittest.defaultTestLoader.getTestCaseNames(Tests)
selected = [n for n in names if target == "all" or target in n.split("_")]
if not selected:
    sys.exit("未知任务或空集合")
r = unittest.TextTestRunner(verbosity=2).run(
    unittest.TestSuite(Tests(n) for n in selected)
)
report = dict(
    time=time.strftime("%F %T %z"),
    cases=selected,
    total=r.testsRun,
    failed=len(r.failures + r.errors),
    skipped=len(r.skipped),
)
out = pathlib.Path(os.environ.get("MOXU_TEST_OUTPUT", "test-results/python"))
out = out / (target + "-" + str(time.time_ns()) + ".json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(report, out)
sys.exit(int(not r.wasSuccessful() or bool(r.skipped) or r.testsRun != len(selected)))
