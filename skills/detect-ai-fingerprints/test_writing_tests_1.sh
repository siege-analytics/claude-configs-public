#!/bin/bash
# Test: writing-tests:1 detectors in scan_ast.py and their scan.sh wiring (#1939)

set -uo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SCAN="$SCRIPT_DIR/scan_ast.py"
SCAN_SH="$SCRIPT_DIR/scan.sh"

PASS=0
FAIL=0
FAILED=()

ok() { PASS=$((PASS + 1)); printf '  [PASS] %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); FAILED+=("$1"); printf '  [FAIL] %s\n' "$1"; printf '         %s\n' "$2"; }

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
REPO="$TMP/repo"
mkdir -p "$REPO/tests" "$REPO/pkg"
git init -q "$REPO"
git -C "$REPO" config user.email "t@example.test"
git -C "$REPO" config user.name "test"
git -C "$REPO" config core.excludesFile /dev/null  # a global ignore can hide tests/
NUMBER=0

# expect <rule or none> <name> [the only line reported], with the test source on stdin
expect() {
    local wanted="$1" name="$2" only="${3:-}" file out rc found
    NUMBER=$((NUMBER + 1))
    file="$REPO/tests/test_case_$NUMBER.py"
    cat > "$file"
    out=$(python3 -B "$SCAN" "$file" 2>&1); rc=$?
    found=$(grep -oE 'writing-tests-1-[a-z-]+' <<< "$out" | sort -u | tr '\n' ' ')
    if [[ "$wanted" == none && "$rc" -eq 0 && -z "$out" ]]; then
        ok "silent: $name"
    elif [[ "$wanted" != none && "$rc" -eq 1 && "$found" == "writing-tests-1-$wanted " ]]; then
        if [[ $(grep -cE '^(async )?def test_' "$file") -gt 1 && $(grep -c . <<< "$out") -ne $(grep -cE '^(async )?def test_' "$file") ]]; then
            bad "$wanted: $name" "not every test was reported: $out"
            return
        fi
        if [[ -n "$only" && "$(cut -d: -f2 <<< "$out")" != "$only" ]]; then
            bad "$wanted: $name" "expected only line $only: $out"
            return
        fi
        ok "$wanted: $name"
    else
        bad "$wanted: $name" "rc=$rc out=$out"
    fi
}

echo "-- no assertion"
expect no-assertion "calls the code and checks nothing" <<'EOF'
def test_total():
    total([1, 2])
EOF
expect no-assertion "async test" <<'EOF'
async def test_total():
    await total([1, 2])
EOF
expect no-assertion "method of a TestCase" <<'EOF'
import unittest
class Totals(unittest.TestCase):
    def test_total(self):
        total([1, 2])
EOF
expect no-assertion "method named without an underscore" 3 <<'EOF'
import unittest
class Totals(unittest.TestCase):
    def testvalue(self):
        total([1, 2])
EOF
expect no-assertion "comparison whose result is dropped" <<'EOF'
def test_total():
    total([1, 2]) == 3
EOF
expect no-assertion "mock assertion that is never called" <<'EOF'
def test_total(client):
    total(client)
    client.get.assert_called_once
EOF
expect no-assertion "every failure is swallowed" <<'EOF'
def test_total():
    try:
        total([])
    except ValueError:
        pass
EOF
expect no-assertion "same-file helper checks nothing" <<'EOF'
def run(values):
    return total(values)
def test_total():
    run([1, 2])
EOF
expect no-assertion "mutually recursive helpers check nothing" <<'EOF'
def first(n):
    return second(n)
def second(n):
    return first(n)
def test_total():
    first(1)
EOF
expect no-assertion "noqa without a reason" <<'EOF'
def test_total():  # noqa: writing-tests-1
    total([1, 2])
EOF
expect no-assertion "noqa for a different rule" <<'EOF'
def test_total():  # noqa: writing-tests-15 empty input must not raise
    total([1, 2])
EOF
expect no-assertion "noqa text inside a string" <<'EOF'
def test_total():
    total("# noqa: writing-tests-1 empty input must not raise")
EOF
expect none "plain, unittest, mock, numpy and pandas assertions" <<'EOF'
import unittest
import numpy as np
import pandas as pd
def test_plain():
    assert total([1]) == 1
def test_mock(client):
    total(client)
    client.get.assert_called_once_with("/")
def test_numpy():
    np.testing.assert_allclose(total([1]), 1)
def test_pandas():
    pd.testing.assert_frame_equal(total([1]), frame)
class Totals(unittest.TestCase):
    def test_equal(self):
        self.assertEqual(total([1]), 1)
    def test_fail(self):
        if total([1]) != 1:
            self.fail("wrong total")
EOF
expect none "pytest.raises, pytest.warns and warnings turned into errors" <<'EOF'
import pytest
import warnings
def test_raises():
    with pytest.raises(ValueError):
        total(None)
def test_warns():
    with pytest.warns(UserWarning):
        total([])
def test_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        total([1])
EOF
expect none "hypothesis property" <<'EOF'
from hypothesis import given, strategies as st
@given(st.lists(st.integers()))
def test_total_accepts_any_list(values):
    total(values)
EOF
expect none "helpers that assert by name, by body, through a class and a fixture" <<'EOF'
import pytest
from elsewhere import assert_round_trip, verify_ledger
def compare(actual, expected):
    if actual != expected:
        raise AssertionError(actual)
def outer(value):
    compare(value, 3)
class Recorder:
    def finish(self):
        assert self.calls
@pytest.fixture
def ledger():
    yield []
    assert closed()
def test_imported_name():
    assert_round_trip(total)
def test_imported_verifier():
    verify_ledger(total([1]))
def test_body():
    outer(total([1, 2]))
def test_class():
    recorder = Recorder()
    recorder.finish()
def test_fixture(ledger):
    total(ledger)
EOF
expect none "child process whose failure is raised" <<'EOF'
import subprocess
import sys
def test_child():
    subprocess.run([sys.executable, "-c", "assert total()"], check=True, timeout=5)
EOF
expect none "skipped test, fixture, nested function and plain helper class" <<'EOF'
import pytest
@pytest.mark.skip(reason="set TOTALS_URL to run")
def test_remote():
    total([])
def test_remote_later():
    pytest.skip("set TOTALS_URL to run")
@pytest.fixture
def test_data():
    return [1]
class Client:
    def test_connection(self):
        return True
def test_nested():
    def test_inner():
        total([])
    assert total([1]) == 1
EOF
expect none "deliberate no-exception test with a reason" <<'EOF'
def test_same_line():  # noqa: writing-tests-1 an empty list must not raise
    total([])
# noqa: writing-tests-1 an empty list must not raise
def test_line_above():
    total([])
def test_inside():
    # noqa: writing-tests-1 (an empty list must not raise)
    total([])
EOF

expect none "short reason, and a reason after another code" <<'EOF'
def test_short():  # noqa: writing-tests-1 a smoke test
    total([])
def test_shared():  # noqa: E501, writing-tests-1 an empty list must not raise
    total([])
EOF
expect none "checks supplied by marks, fixtures, cleanup and inherited teardown" <<'EOF'
import pytest
import unittest
from pytest_bdd import scenario
@pytest.fixture(name="leaks")
def check_leaks():
    yield
    assert not open_files()
@pytest.mark.usefixtures("leaks")
def test_mark():
    total([1])
def test_by_name(request):
    request.getfixturevalue("leaks")
    total([1])
@scenario("total.feature", "adds numbers")
def test_scenario():
    pass
def test_golden(data_regression):
    data_regression.check(total([1]))
def test_status(process):
    process.check_returncode()
class Base(unittest.TestCase):
    def tearDown(self):
        self.assertEqual(open_files(), 0)
class TotalsTest(Base):
    def test_total(self):
        total([1])
class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.finish)
    def finish(self):
        assert not open_files()
    def test_total(self):
        total([1])
EOF
expect none "autouse fixture that asserts after the test" <<'EOF'
import pytest
@pytest.fixture(autouse=True)
def no_leaks():
    yield
    assert not open_files()
def test_total():
    total([1])
EOF
expect no-assertion "autouse fixture of another class" 10 <<'EOF'
import pytest
class TestA:
    @pytest.fixture(autouse=True)
    def no_leaks(self):
        yield
        assert not open_files()
    def test_total(self):
        total([1])
class TestB:
    def test_total(self):
        total([1])
EOF
expect no-assertion "statistics function with a regression name" <<'EOF'
def test_fit():
    linear_regression([1], [2])
EOF
expect no-assertion "setup that asserts is not a check of the test" <<'EOF'
import unittest
class TotalsTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(ready())
    def test_total(self):
        total([1])
EOF
expect none "skipped class" <<'EOF'
import unittest
@unittest.skip("set TOTALS_URL to run")
class TotalsTest(unittest.TestCase):
    def test_total(self):
        total([1])
EOF
expect none "skipped module" <<'EOF'
import pytest
pytestmark = [pytest.mark.skip(reason="set TOTALS_URL to run")]
def test_total():
    total([1])
EOF

# A helper in another test file, and a conftest fixture, are followed.
cat > "$REPO/tests/helpers.py" <<'EOF'
class Runner:
    def both(self, value):
        assert value
EOF
cat > "$REPO/tests/conftest.py" <<'EOF'
import pytest
@pytest.fixture
def closes():
    yield
    assert closed()
EOF
expect none "helper imported from another test file, and a conftest fixture" <<'EOF'
import helpers
def test_runner():
    runner = helpers.Runner()
    runner.both(total([1]))
def test_closes(closes):
    total([1])
EOF
cat > "$REPO/pkg/engine.py" <<'EOF'
def both(value):
    assert value
EOF
expect no-assertion "production import is not a helper" <<'EOF'
from pkg.engine import both
def test_engine():
    both(1)
EOF

echo "-- always true"
always_true() {
    expect always-true "$1" <<EOF
def test_total(self):
    result = total([1])
    $1
EOF
}
always_true 'assert True'
always_true 'assert "total works"'
always_true 'assert (result == 1, "message")'
always_true 'assert not False'
always_true 'assert result is result'
always_true 'assert len(result) == len(result)'
always_true 'assert [result] == [result]'
always_true 'assert 1 == 1'
always_true 'assert 1 <= 1'
always_true 'assert 1 >= 1'
always_true 'self.assertEqual(1, 1)'
always_true 'assert result is None or True'
always_true 'self.assertTrue(True)'
always_true 'assert result is result  # noqa: writing-tests-1'
expect none "assertions that only look always true" <<'EOF'
def test_total(rows):
    assert total([1]) == total([1])
    assert next(rows) == next(rows)
    assert rows.cached is rows.cached
    assert rows.first == rows.last
    assert rows != rows.copy()
    assert () == rows.empty
    assert (*rows,)
    assert rows[0] == rows[1]
    assert rows.ready and True
    assert 0 <= rows.size
EOF
expect none "a value that may be NaN compared with itself" <<'EOF'
def test_total(self):
    result = total([1])
    assert result == result
    assert result <= result
    assert -result == -result
    assert (-result,) == (-result,)
    self.assertEqual(result, result)
EOF
expect none "properties and items that may differ on each read" <<'EOF'
def test_total(rows):
    assert rows.value == rows.value
    assert rows[0] == rows[0]
    assert len(rows.values) == len(rows.values)
    assert (rows.value,) == (rows.value,)
EOF
expect none "tests of a class's own equality and ordering" <<'EOF'
def test_money_equality(money):
    assert money == money
def test_money(a, b):
    assert a == a
    assert a != b
    assert a <= a
def test_nan(value):
    assert not value == value
EOF
expect none "comparison that is expected to raise" <<'EOF'
import pytest
def test_total(a):
    with pytest.raises(TypeError):
        assert a <= a
EOF
expect none "always-true assertion with a reason" <<'EOF'
def test_total():
    assert total([1]) == 1
    # noqa: writing-tests-1 proves the interpreter reached this line
    assert True
EOF

echo "-- patched subject"
expect patched-subject "decorator replaces the method the test calls" <<'EOF'
from unittest.mock import patch
from pkg.client import Client
@patch("pkg.client.Client.fetch")
def test_fetch(mock_fetch):
    mock_fetch.return_value = 3
    client = Client()
    assert client.fetch("x") == 3
EOF
expect patched-subject "with patch.object over the function the test calls" <<'EOF'
from unittest import mock
from pkg import client
def test_fetch():
    with mock.patch.object(client, "fetch", return_value=3) as fake:
        result = client.fetch("x")
    fake.assert_called_once_with("x")
    assert result == 3
EOF
expect patched-subject "monkeypatch over the function the test calls" <<'EOF'
import pkg.client as client
def test_fetch(monkeypatch):
    monkeypatch.setattr(client, "fetch", lambda key: 3)
    assert client.fetch("x") == 3
EOF
expect patched-subject "monkeypatch with a fake defined in the test" <<'EOF'
from pkg import client
def test_fetch(monkeypatch):
    def fake_fetch(key):
        return 3
    monkeypatch.setattr(client, "fetch", fake_fetch)
    assert client.fetch("x") == 3
EOF
expect patched-subject "injected mock, literal expectation and parameter" <<'EOF'
import pytest
from unittest.mock import patch
from pkg import client
@patch("pkg.client.fetch")
def test_injected(fake_fetch):
    fake_fetch.return_value = 3
    assert client.fetch("x") == 3
def test_literal():
    expected = {"a": 1}
    with patch("pkg.client.fetch", return_value=expected):
        assert client.fetch("x") == expected
@pytest.mark.parametrize("key", ["x"])
def test_parameter(key):
    with patch("pkg.client.fetch", return_value="x"):
        assert client.fetch(key) == key
EOF
expect patched-subject "patcher that is started and stopped" <<'EOF'
from unittest.mock import patch
from pkg import client
def test_fetch():
    patcher = patch("pkg.client.fetch", return_value=3)
    patcher.start()
    assert client.fetch("x") == 3
    patcher.stop()
EOF
expect patched-subject "function imported while the patch is active" <<'EOF'
from unittest.mock import patch
def test_fetch():
    with patch("pkg.client.fetch", return_value=3):
        from pkg.client import fetch
        assert fetch("x") == 3
EOF
expect none "collaborator patched in the same module" <<'EOF'
from unittest.mock import patch
from pkg import client
from pkg.client import Client
@patch("pkg.client.fetch")
def test_load(mock_fetch):
    mock_fetch.return_value = 3
    assert client.load("x") == 3
def test_method():
    c = Client()
    with patch.object(c, "fetch", return_value=3):
        assert c.load("x") == 3
def test_expected_value(monkeypatch):
    monkeypatch.setattr(client, "now", lambda: 5)
    assert client.stamp() == client.now()
EOF
expect none "the real function still runs" <<'EOF'
from unittest.mock import patch
from pkg import client
from pkg.client import fetch
def test_bound_before_patch():
    with patch("pkg.client.fetch"):
        assert fetch("x") == 3
def test_wraps():
    with patch.object(client, "fetch", wraps=client.fetch):
        assert client.fetch("x") == 3
def test_after_patch():
    with patch.object(client, "fetch"):
        pass
    assert client.fetch("x") == 3
def test_before_patch(monkeypatch):
    assert client.fetch("x") == 3
    monkeypatch.setattr(client, "fetch", None)
EOF
expect none "replacement that may run the real function" <<'EOF'
from unittest.mock import patch
from pkg import client
from pkg.client import fetch
REAL = client.fetch
def test_wraps_imported_name():
    with patch("pkg.client.fetch", wraps=fetch):
        assert client.fetch("x") == 3
def test_side_effect():
    with patch.object(client, "fetch", side_effect=REAL):
        assert client.fetch("x") == 3
def test_wrapper(monkeypatch):
    monkeypatch.setattr(client, "fetch", lambda key: REAL(key))
    assert client.fetch("x") == 3
def test_local_import_before_patch():
    from pkg.client import fact
    with patch("pkg.client.fact", return_value=6):
        assert fact(4) == 24
EOF
expect none "real code beside the patched call" <<'EOF'
from unittest.mock import patch
from pkg import api
from pkg.store import Store
def test_input():
    with patch.object(api, "send") as send:
        api.send(api.build_payload(3))
    send.assert_called_once_with({"n": 3})
def test_property(order):
    with patch.object(api, "send") as send:
        api.send(order.total)
    send.assert_called_once_with(5)
def test_context_manager():
    store = Store()
    with patch.object(store, "execute", return_value=1):
        with store:
            assert store.execute("x") == 1
def test_context_fixture(conn):
    with patch.object(api, "fetch", return_value=1):
        with conn:
            api.fetch("x")
    assert conn.closed
def test_iteration():
    store = Store()
    with patch.object(store, "load", return_value=[]):
        store.load()
        assert list(store) == []
EOF
expect none "patched subject with a reason" <<'EOF'
from unittest.mock import patch
from pkg import client
# noqa: writing-tests-1 checks that patching this name takes effect
def test_fetch():
    with patch.object(client, "fetch", return_value=3):
        assert client.fetch("x") == 3
EOF

echo "-- only test files"
cat > "$REPO/pkg/probe.py" <<'EOF'
def test_total():
    total([])
EOF
out=$(python3 -B "$SCAN" "$REPO/pkg/probe.py" 2>&1); rc=$?
if [[ "$rc" -eq 0 && -z "$out" ]]; then ok "production module is not scanned"; else bad "production module" "rc=$rc out=$out"; fi

for name in conftest.py factories.py; do
    printf 'def test_user():\n    return {}\n' > "$REPO/tests/$name"
    out=$(python3 -B "$SCAN" "$REPO/tests/$name" 2>&1); rc=$?
    if [[ "$rc" -eq 0 && -z "$out" ]]; then ok "pytest does not collect functions in $name"; else bad "$name" "rc=$rc out=$out"; fi
done

echo "-- changed tests only, through scan.sh"
cd "$REPO" || exit 1
rm -f tests/*.py pkg/*.py
OLD=tests/test_old.py
# wired <rc> <finding or empty> <name> <scan.sh args...>
wired() {
    local want_rc="$1" want="$2" name="$3" out rc found
    shift 3
    out=$(bash "$SCAN_SH" "$@" 2>&1); rc=$?
    found=$(grep -oE '^tests/[a-z_]+\.py:[0-9]+:writing-tests-1-[a-z-]+' <<< "$out" | tr '\n' ' ')
    if [[ "$rc" -eq "$want_rc" && "${found% }" == "$want" ]]; then ok "$name"; else bad "$name" "rc=$rc out=$out"; fi
}
drop_lines() { sed "$1" "$OLD" > "$TMP/edited" && cp "$TMP/edited" "$OLD"; }
cat > "$OLD" <<'EOF'
def test_hollow():
    total([1])


def test_checked():
    value = total([1])
    assert value == 1


def test_other():
    assert total([2]) == 2
EOF
git add "$OLD" && git commit -qm seed || { echo "fixture setup failed" >&2; exit 1; }
BASE_SHA=$(git rev-parse HEAD)
cat >> "$OLD" <<'EOF'


def test_added():
    assert total([3]) == 3
EOF
git add "$OLD"
wired 0 "" "an old hollow test does not block a new good test in its file"
cat >> "$OLD" <<'EOF'


def test_bad():
    total([4])
EOF
git add "$OLD"
wired 1 "$OLD:18:writing-tests-1-no-assertion" "a new hollow test is reported when staged"
git commit -qm bad
wired 1 "$OLD:18:writing-tests-1-no-assertion" "a committed range is reported" --changed-tests "$BASE_SHA"
git checkout -q "$BASE_SHA"
drop_lines '/assert value == 1/d'
wired 1 "$OLD:5:writing-tests-1-no-assertion" "removing the only assertion is reported" --working
git checkout -q "$BASE_SHA" -- "$OLD"
drop_lines '/^def test_checked/,/assert value/d'
wired 0 "" "removing the test after an old hollow test is not reported" --working
git checkout -q "$BASE_SHA" -- "$OLD"
drop_lines 's/total(\[1\])$/total([9])/'
git commit -qm "edit old hollow test" "$OLD"
git config diff.noprefix true
git config color.ui always
wired 1 "$OLD:1:writing-tests-1-no-assertion" "editing an old hollow test reports it, whatever the diff prefix setting" --changed-tests "$BASE_SHA"
git checkout -q "$BASE_SHA"
git mv "$OLD" tests/test_moved.py
git commit -qm "move tests"
wired 0 "" "moving a file does not report its old hollow test" --changed-tests "$BASE_SHA"
git checkout -q "$BASE_SHA"
cat > "$OLD" <<'EOF'
@given(
    numbers()
)
def test_property(n):
    total([n])
EOF
git commit -qm property "$OLD"
drop_lines '1,3d'
wired 1 "$OLD:1:writing-tests-1-no-assertion" "removing the decorator that checks is reported" --working
printf 'def test_first():\n    value = 1\n    assert True\n\n\ndef test_second():\n    assert True\n' > "$OLD"
git commit -qm "old always-true assertions" "$OLD"
drop_lines 's/value = 1/value = 2/'
wired 1 "$OLD:3:writing-tests-1-always-true" "editing a test reports its old always-true assertion, and no other test's" --working
printf 'def test_hollow():\n    total([1])' > "$OLD"
git commit -qm "no final newline" "$OLD"
printf '\n\n\ndef test_good():\n    assert total([2]) == 2\n' >> "$OLD"
wired 0 "" "appending after a missing final newline does not report the old test" --working
wired 2 "" "an unknown base is an incomplete scan" --changed-tests no-such-branch

echo
printf 'Results: %d passed, %d failed\n' "$PASS" "$FAIL"
if [ "$FAIL" -gt 0 ]; then
    for n in "${FAILED[@]}"; do printf '  - %s\n' "$n"; done
    exit 1
fi
exit 0
