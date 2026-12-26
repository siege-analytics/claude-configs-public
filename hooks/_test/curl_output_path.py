#!/usr/bin/env python3
"""Literal curl download output path (#1866).

A fully modelled `curl [benign options] -o FILE https://HOST/PATH` writes only
FILE, so FILE replaces the session cwd as the mutation target and the bound
Task's scope decides it. Option values (-A, --max-time, ...) are consumed, not
read as paths. Every other curl shape (uploads, config files, remote-name
writes, credentials, expansion, unknown options, several URLs) keeps the
generic model, where the cwd stays a target, so a Task scoped away from the
cwd still refuses it. The real task-mutation-guard hook decides each case.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_keyed_gates as fixture  # noqa: E402

q = shlex.quote
FONTS = 'https://fonts.googleapis.com/css2?family=Inter:wght@400;700&display=swap'


class CurlOutputPath(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Gates()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.ws = self.f.ws
        subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', 'init', '-q', str(self.ws)], check=True,
                       capture_output=True, timeout=30)
        self.scope = self.ws / 'assets/fonts/_staging'
        self.scope.mkdir(parents=True)
        self.outside = self.ws  # the session cwd: a repository the Task does not scope
        self.elsewhere = self.ws / 'elsewhere'
        self.elsewhere.mkdir()
        self.target = str(self.scope / 'google-ttf.css')
        # Hermetic: no implicit curlrc from the real home directory.
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.f.env['HOME'] = self.home.name
        for name in ('CURL_HOME', 'XDG_CONFIG_HOME'):
            self.f.env.pop(name, None)
        patcher = mock.patch.dict(os.environ, {'HOME': self.home.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ('CURL_HOME', 'XDG_CONFIG_HOME'):
            os.environ.pop(name, None)
        self.f.task('curl1866', self.scope)
        for p in (self.ws / 'sessions/one/tasks').glob('*/*.json'):
            data = json.loads(p.read_text())
            data['repo_root'] = str(self.ws)
            fixture.write(p, data)

    def shape(self, command, cwd=None):
        return fixture.r.action(command, str(cwd or self.outside))

    def assert_modelled(self, command, expected):
        shape = self.shape(command)
        self.assertFalse(shape.get('error'), shape)
        self.assertEqual(shape['paths'], [expected], shape)
        self.assertEqual(shape['fallback_paths'], [], shape)

    def assert_unmodelled(self, command):
        """Not the bounded shape: cwd stays a target (or the command is refused)."""
        shape = self.shape(command)
        self.assertTrue(shape.get('error') or str(self.outside) in shape['fallback_paths'], shape)

    def assert_refused(self, command, cwd=None):
        self.assert_unmodelled(command)
        self.f.assertGate(2, command, cwd=cwd or self.outside)

    # --- positive ----------------------------------------------------------

    def test_reported_command_shape_is_authorized_by_its_output_path(self):
        reported = (f"curl -sS -A 'Chrome/124.0.0.0' --max-time 30 --retry 2 -o {q(self.target)} {q(FONTS)}")
        for command in (reported, f'CCP_TASK_ID=curl1866 {reported}'):
            with self.subTest(command=command):
                self.assert_modelled(command, self.target)
                self.f.assertGate(0, command, cwd=self.outside)

    def test_benign_option_arities_consume_their_values(self):
        forms = [
            f'curl -sS -A Chrome/124.0.0.0 -o {q(self.target)} {q(FONTS)}',
            f'curl -sS -A "Mozilla/5.0 (Macintosh) Chrome/124.0.0.0" -o {q(self.target)} {q(FONTS)}',
            f'curl --silent --show-error --user-agent Chrome/124.0.0.0 --output {q(self.target)} {q(FONTS)}',
            f'curl -sSfL --max-time 20 --connect-timeout 5 --retry 3 --retry-delay 2 --max-redirs 5 -o {q(self.target)} {q(FONTS)}',
            f'curl -sSfLo {q(self.target)} {q(FONTS)}',
            f'curl -sS -o{q(self.target)} {q(FONTS)}',
            f'curl -sS -m 20 -o {q(self.target)} {q(FONTS)}',
            f'curl -sS -X GET --request GET --compressed -o {q(self.target)} {q(FONTS)}',
            f"curl -sS -H 'Accept: text/css' -H 'Accept-Language: en' -o {q(self.target)} {q(FONTS)}",
            f'curl -q -sS -o {q(self.target)} {q(FONTS)}',
            f'curl {q(FONTS)} -sS -o {q(self.target)}',
            f'curl -o {q(self.target)} -sS {q(FONTS)} --max-time 9',
            f'curl -sS --http1.1 --globoff -4 -6 --no-progress-meter --fail-with-body -o {q(self.target)} {q(FONTS)}',
            # curl takes the next argument verbatim as the -A value, even when it looks like an option.
            f'curl -sS -A -T -o {q(self.target)} {q(FONTS)}',
        ]
        for command in forms:
            with self.subTest(command=command):
                self.assert_modelled(command, self.target)
                self.f.assertGate(0, command, cwd=self.outside)

    def test_relative_output_resolves_from_effective_directory(self):
        command = f'cd {q(str(self.scope))} && curl -sS -A Chrome/124.0.0.0 -o google-ttf.css {q(FONTS)}'
        self.assertEqual(self.shape(command)['paths'], [self.target])
        self.f.assertGate(0, command, cwd=self.outside)
        # The same relative form from an out-of-scope cwd is an out-of-scope write.
        self.f.assertGate(2, f'curl -sS -o google-ttf.css {q(FONTS)}', cwd=self.outside)

    def test_existing_single_link_regular_output_is_allowed(self):
        Path(self.target).write_text('old')
        command = f'curl -sS -o {q(self.target)} {q(FONTS)}'
        self.assert_modelled(command, self.target)
        self.f.assertGate(0, command, cwd=self.outside)

    # --- outputs the Task does not own ------------------------------------

    def test_output_outside_scope_or_escaping_it_is_refused(self):
        link_dir = self.scope / 'escape'
        link_dir.symlink_to(self.elsewhere, target_is_directory=True)
        link_file = self.scope / 'link.css'
        link_file.symlink_to(self.elsewhere / 'victim.css')
        cases = [
            str(self.elsewhere / 'x.css'),
            str(self.ws / 'sessions/two/data/x.css'),  # another session's data
            str(self.scope / '..' / 'x.css'),
            str(self.scope / 'sub/../../x.css'),
            str(link_dir / 'x.css'),
            str(link_file),
        ]
        for output in cases:
            command = f'curl -sS -o {q(output)} {q(FONTS)}'
            with self.subTest(output=output):
                self.f.assertGate(2, command, cwd=self.outside)
                self.f.assertGate(2, command, cwd=self.scope)  # cwd in scope cannot launder it
        # A `..` component is never modelled, even when it lands back in scope:
        # it earns no authority beyond what the generic cwd model already gave.
        dotdot = f'curl -sS -o {q(str(self.scope) + "/../_staging/x.css")} {q(FONTS)}'
        self.assert_unmodelled(dotdot)
        self.f.assertGate(2, dotdot, cwd=self.outside)
        self.assertFalse((self.elsewhere / 'x.css').exists())

    def test_hardlinked_or_special_output_is_refused(self):
        victim = self.elsewhere / 'victim.css'
        victim.write_text('v')
        alias = self.scope / 'alias.css'
        os.link(victim, alias)
        command = f'curl -sS -o {q(str(alias))} {q(FONTS)}'
        self.assertTrue(self.shape(command).get('error'))
        self.f.assertGate(2, command, cwd=self.outside)
        directory = f'curl -sS -o {q(str(self.scope))} {q(FONTS)}'
        self.assertTrue(self.shape(directory).get('error') or str(self.outside) in self.shape(directory)['fallback_paths'])
        self.f.assertGate(2, directory, cwd=self.outside)

    def test_unusable_output_names_are_not_modelled(self):
        for output in ('-', '/dev/null', '/dev/stdout', '/dev/fd/1', '/dev/stderr', '/proc/self/fd/1',
                       str(self.scope) + '/', '~/x.css', '-x.css', '=python3', ''):
            command = f'curl -sS -o {q(output)} {q(FONTS)}'
            with self.subTest(output=output):
                self.assert_refused(command)

    # --- shell expansion, globs, redirection ------------------------------

    def test_expansion_globs_substitution_and_redirection_are_refused(self):
        t = self.target
        cases = [
            f'curl -sS -o "$HOME/x.css" {q(FONTS)}',
            f'curl -sS -o {q(str(self.scope))}/$(printf a).css {q(FONTS)}',
            f'curl -sS -o {q(str(self.scope))}/`printf a`.css {q(FONTS)}',
            f'curl -sS -o {q(str(self.scope))}/*.css {q(FONTS)}',
            f'curl -sS -o {q(str(self.scope))}/?.css {q(FONTS)}',
            f"curl -sS -o '{self.scope}/*.css' {q(FONTS)}",
            f"curl -sS -o '{self.scope}/[ab].css' {q(FONTS)}",
            f"curl -sS -o '{self.scope}/{{a,b}}.css' {q(FONTS)}",
            f"curl -sS -o '{self.scope}/#1.css' {q(FONTS)}",
            f'curl -sS -o ~/x.css {q(FONTS)}',
            f'curl -sS -o {q(t)} https://fonts.googleapis.com/$(printf css)',
            f'curl -sS -o {q(t)} {q(FONTS)} > {q(str(self.elsewhere / "r.txt"))}',
            f'curl -sS -o {q(t)} {q(FONTS)} 2> {q(str(self.elsewhere / "e.txt"))}',
            f'curl -sS -o {q(t)} {q(FONTS)} | tee {q(str(self.elsewhere / "t.txt"))}',
            f'curl -sS -o {q(t)} {q(FONTS)} && touch {q(str(self.elsewhere / "z"))}',
        ]
        for command in cases:
            with self.subTest(command=command):
                self.f.assertGate(2, command, cwd=self.outside)

    # --- classes that must never be modelled ------------------------------

    def test_uploads_and_request_bodies_are_refused(self):
        for options in ('-T /etc/hosts', '--upload-file /etc/hosts', '-d x=1', '--data x=1', '--data-raw x=1',
                        '--data-binary @/etc/hosts', '--data-urlencode a=b', '-F a=@/etc/hosts', '--form a=b',
                        '--form-string a=b', '-X POST', '-X PUT', '-X DELETE', '--request PATCH', '-XPOST',
                        '-G', '--json {}', '--post301', '-I', '-X get'):
            command = f'curl -sS {options} -o {q(self.target)} {q(FONTS)}'
            with self.subTest(options=options):
                self.assert_refused(command)

    def test_config_files_remote_name_writes_and_side_outputs_are_refused(self):
        for options in ('-K /etc/hosts', '--config /etc/hosts', '-K-', '-O', '-J', '-OJ', '-sSO', '--remote-name',
                        '--remote-name-all', '--remote-header-name', '-c jar', '--cookie-jar jar', '-D h', '--dump-header h',
                        '--trace t', '--trace-ascii t', '-w %{url}', '--stderr e', '--create-dirs', '--output-dir /tmp',
                        '--libcurl x.c', '-o second.css', '--next', '--parallel', '-Z', '-:'):
            command = f'curl -sS {options} -o {q(self.target)} {q(FONTS)}'
            with self.subTest(options=options):
                self.assert_refused(command)
        self.assert_refused(f'curl -sS -O {q(FONTS)}')

    def test_unknown_unmodelled_and_abbreviated_options_fail_closed(self):
        for options in ('--frobnicate', '-k', '--insecure', '--proxy http://p', '-x http://p', '--cacert c', '--resolve a:1:2',
                        '--silen', '--out ' + q(self.target), '--no-silent', '-sSz', '--max-time=5', '--output=' + q(self.target),
                        '--retry x', '--max-time -1', '--retry 99999999', '-e http://r', '--referer http://r',
                        '--netrc', '-n', '--proto =all', '--', '-H @/etc/hosts', '-H "Cookie: a=b"', '-H "X-Thing: 1"',
                        '-H "Accept: a\nb"', '-A', '-m', '-A @/etc/hosts', '-A ~', '-A ~root', '-A =python3',
                        '-sS -q', '-sS --disable', '-q -q', '-o'):
            command = f'curl -sS {options} -o {q(self.target)} {q(FONTS)}'
            with self.subTest(options=options):
                self.assert_refused(command)

    def test_non_https_or_non_literal_urls_are_refused(self):
        for url in ('http://fonts.googleapis.com/css', 'ftp://example.com/a', 'file:///etc/hosts', 'HTTPS://example.com/a',
                    'fonts.googleapis.com/css', '//example.com/a', 'https://', 'https://[::1]/a', 'https://example.com/[1-3].css',
                    'https://example.com/{a,b}.css', 'https://user:pw@example.com/a', 'https://user@example.com/a',
                    'https://example.com/a b', 'https://example.com/a\\b', 'https://exa mple.com/', 'https://$HOST/a',
                    'https://example.com/`id`', 'https://example.com/$(id)', '-sS', '', 'https://ex_ample.com/a'):
            command = f'curl -sS -o {q(self.target)} {q(url)}'
            with self.subTest(url=url):
                self.assert_refused(command)

    def test_credentials_and_tokens_are_refused(self):
        for options in ('-u user:pass', '--user user:pass', '-u user', '-H "Authorization: Bearer abc"',
                        '--header "authorization: basic abc"', '--oauth2-bearer abc', '-A "Bearer abc"',
                        '-H "X-Api-Key: abc"', '--aws-sigv4 x', '--cert c', '--key k', '--netrc-file n', '-b a=b',
                        '--cookie a=b', '-H "Accept: token abc"', '-A ghp_abcdefghijkl', '-A AKIAABCDEFGHIJKL',
                        '-A eyJhbGciOiJIUzI1NiJ9', '-A sk-abcdefghijkl'):
            command = f'curl -sS {options} -o {q(self.target)} {q(FONTS)}'
            with self.subTest(options=options):
                self.assert_refused(command)
        for url in ('https://example.com/a?token=abc', 'https://example.com/a?api_key=abc', 'https://example.com/a?access-key=1',
                    'https://example.com/a?password=1', 'https://example.com/Bearer/a'):
            with self.subTest(url=url):
                self.assert_refused(f'curl -sS -o {q(self.target)} {q(url)}')

    def test_zero_or_several_urls_or_outputs_are_refused(self):
        other = 'https://example.com/b.css'
        for command in (f'curl -sS -o {q(self.target)}',
                        f'curl -sS {q(FONTS)} {q(other)} -o {q(self.target)}',
                        f'curl -sS -o {q(self.target)} {q(FONTS)} -o {q(self.target)} {q(other)}',
                        f'curl -sS -o {q(self.target)} {q(FONTS)} --next -o {q(str(self.elsewhere / "b.css"))} {q(other)}',
                        f'curl -sS {q(FONTS)}',
                        f'curl -sS -o {q(self.target)} -o {q(self.target)} {q(FONTS)}'):
            with self.subTest(command=command):
                self.assert_refused(command)

    def test_implicit_curlrc_is_not_trusted(self):
        command = f'curl -sS -o {q(self.target)} {q(FONTS)}'
        self.f.assertGate(0, command, cwd=self.outside)
        rc = Path(self.home.name) / '.curlrc'
        rc.write_text('output = "/elsewhere/x"\n')
        self.assert_refused(command)
        # -q first disables curlrc, so the same transfer is bounded again.
        self.f.assertGate(0, f'curl -q -sS -o {q(self.target)} {q(FONTS)}', cwd=self.outside)
        rc.unlink()
        (Path(self.home.name) / '.config').mkdir()
        (Path(self.home.name) / '.config/curlrc').write_text('url = https://example.com/\n')
        self.assert_refused(command)

    def test_wrappers_and_other_executables_do_not_borrow_the_model(self):
        for command in (f'env curl -sS -o {q(self.target)} {q(FONTS)}',
                        f'command curl -sS -o {q(self.target)} {q(FONTS)}',
                        f'/usr/bin/curl -sS -o {q(self.target)} {q(FONTS)}',
                        f'wget -O {q(self.target)} {q(FONTS)}',
                        f'FOO=1 curl -sS -o {q(self.target)} {q(FONTS)}',
                        f'sudo curl -sS -o {q(self.target)} {q(FONTS)}',
                        f'curl -sS -o {q(self.target)} {q(FONTS)} | sh'):
            with self.subTest(command=command):
                self.f.assertGate(2, command, cwd=self.outside)

    # --- #1866 follow-up: command-line context the lane cannot see ----------

    def use_home(self, directory):
        """The hook and the classifier both see this HOME (a curlrc there is read by curl)."""
        self.f.env['HOME'] = str(directory)
        patcher = mock.patch.dict(os.environ, {'HOME': str(directory)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_curlrc_created_earlier_in_the_command_is_not_trusted(self):
        s = str(self.scope)
        self.use_home(self.scope)  # the earlier write is then inside the Task scope
        rc = f"printf '%s\\n' 'stderr = \"/outside/log\"' > {q(s + '/.curlrc')}"
        download = f'curl -sS --max-time 1 -o {q(s + "/out")} {q(FONTS)}'
        for joiner in ('&&', ';', '||', '|'):
            with self.subTest(joiner=joiner):
                self.assert_refused(f'{rc} {joiner} {download}')
        for earlier in (f'touch {s}/.curlrc', f'cp /etc/hosts {s}/.curlrc', f'printf x | tee {s}/.curlrc',
                        f'mkdir -p {s}/sub', f'curl -sS -o {s}/.curlrc {q(FONTS)}'):
            with self.subTest(earlier=earlier):
                self.assert_refused(f'{earlier} && {download}')
        # Environment prefixes and exports leave the lane too.
        for prefix in (f'HOME={s}', f'CURL_HOME={s}', f'XDG_CONFIG_HOME={s}'):
            with self.subTest(prefix=prefix):
                self.assert_refused(f'{prefix} {download}')
                self.assert_refused(f'env {prefix} {download}')
                self.assert_refused(f'export {prefix} && {download}')
        self.assertFalse((self.scope / '.curlrc').exists())  # the hook never ran any of it

    def test_curlrc_created_earlier_is_bounded_by_a_first_argument_q(self):
        s = str(self.scope)
        self.use_home(self.scope)
        rc = f"printf '%s\\n' 'stderr = \"/outside/log\"' > {q(s + '/.curlrc')}"
        for flag in ('-q', '--disable'):
            command = f'{rc} && curl {flag} -sS --max-time 1 -o {q(s + "/out")} {q(FONTS)}'
            with self.subTest(flag=flag):
                shape = self.shape(command)
                self.assertFalse(shape.get('error'), shape)
                self.assertEqual(shape['paths'], [s + '/.curlrc', s + '/out'], shape)
                self.assertEqual(shape['fallback_paths'], [], shape)
                self.f.assertGate(0, command, cwd=self.outside)
        # -q is the bound only when it is the first argument.
        self.assert_refused(f'{rc} && curl -sS -q -o {q(s + "/out")} {q(FONTS)}')
        # Every curl needs its own -q after an earlier mutation, a download included.
        first = f'curl -q -sS -o {q(s + "/a.css")} {q(FONTS)}'
        self.f.assertGate(0, f'{first} && curl -q -sS -o {q(s + "/b.css")} {q(FONTS)}', cwd=self.outside)
        self.assert_refused(f'{first} && curl -sS -o {q(s + "/b.css")} {q(FONTS)}')

    def test_curlrc_written_by_a_later_pipeline_element_is_not_trusted(self):
        # Every pipeline element starts together, so a later element can create
        # the curlrc before curl reads it.
        s = str(self.scope)
        self.use_home(self.scope)
        download = f'curl -sS --max-time 1 -o {q(s + "/out")} {q(FONTS)}'
        for later in (f"printf x > {s}/.curlrc", f'cp /etc/hosts {s}/.curlrc', f'tee {s}/.curlrc', f'touch {s}/.curlrc'):
            with self.subTest(later=later):
                self.assert_refused(f'{download} | {later}')
                self.assert_refused(f'cat /etc/hosts | {download} | {later}')
        # A first-argument -q is still the bound, and a pipe alone is not a write.
        bounded = f'curl -q -sS --max-time 1 -o {q(s + "/out")} {q(FONTS)}'
        self.f.assertGate(0, f'{bounded} | printf x > {s}/log.txt', cwd=self.outside)
        self.assert_refused(f'{download} | cat')  # unproven: the left side cannot know what follows
        self.assert_refused(f'cat /etc/hosts | {download} | cat')
        self.f.assertGate(0, f'cat /etc/hosts | {download}', cwd=self.outside)  # last element: nothing runs beside it later

    def test_commands_that_cannot_change_curl_configuration_keep_the_lane(self):
        s = str(self.scope)
        self.use_home(self.scope)
        download = f'curl -sS --max-time 1 -o {q(s + "/out")} {q(FONTS)}'
        for command in (download, f'ls {s} && {download}', f'pwd; {download}', f'cd {s} && curl -sS -o out {q(FONTS)}',
                        f'cd {s} && cd . && curl -sS -o out {q(FONTS)}'):
            with self.subTest(command=command):
                shape = self.shape(command)
                self.assertFalse(shape.get('error'), shape)
                self.assertEqual(shape['fallback_paths'], [], shape)
                self.f.assertGate(0, command, cwd=self.outside)

    def test_double_quoted_backslash_the_tokenizer_drops_is_not_modelled(self):
        work = self.ws / 'work'
        work.mkdir()
        for p in (self.ws / 'sessions/one/tasks').glob('*/*.json'):
            data = json.loads(p.read_text())
            data['scope_paths'] = [str(work / 'aq')]  # a Task owning only /work/aq
            fixture.write(p, data)
        w = str(work)
        forms = [
            f'curl -q -o "{w}/a\\q" {q(FONTS)}',
            f'curl -q --output "{w}/a\\q" {q(FONTS)}',
            f'curl -q -o"{w}/a\\q" {q(FONTS)}',
            f"curl -q -o '{w}/a'\"\\q\" {q(FONTS)}",
            f'curl -q -o "{w}/a\\!q" {q(FONTS)}',
            f'curl -q -sS -A "x\\y" -o {q(w + "/aq")} {q(FONTS)}',  # lossy anywhere leaves the lane
            f'curl -q -o {q(w + "/aq")} "https://example.com/a\\b"',
        ]
        for command in forms:
            with self.subTest(command=command):
                self.assert_refused(command)
        # Bash and the tokenizer agree on these, so they stay literal outputs.
        for command in (f'curl -q -o {q(w + "/aq")} {q(FONTS)}', f'curl -q -o {w}/a\\q {q(FONTS)}', f'curl -q -o "{w}/aq" {q(FONTS)}',
                        f'curl -q -A "Mozilla/5.0 (X)" -o "{w}/aq" {q(FONTS)}'):
            with self.subTest(command=command):
                self.assert_modelled(command, w + '/aq')
                self.f.assertGate(0, command, cwd=self.outside)
        # A real backslash in the name (single quotes, escaped) is never a modelled output.
        for command in (f"curl -q -o '{w}/a\\q' {q(FONTS)}", f'curl -q -o "{w}/a\\\\q" {q(FONTS)}', f'curl -q -o "{w}/a\\$q" {q(FONTS)}',
                        f"curl -q -o $'{w}/a\\q' {q(FONTS)}", f'curl -q -o $"{w}/a\\q" {q(FONTS)}'):
            with self.subTest(command=command):
                self.assert_refused(command)

    def test_tokenizer_flags_exactly_the_double_quoted_backslashes_bash_keeps(self):
        import task_actions
        for body in ('a\\q', 'a\\\\q', 'a\\"q', 'a\\$q', 'a\\`q', 'a\\!q', 'a\\ q', 'a\\/q', 'a\\nq', 'a\\\\\\q', 'ab'):
            word = f'"{body}"'
            bash = subprocess.run(['bash', '-c', 'printf %s ' + word], capture_output=True, text=True, timeout=10).stdout
            lossy = []
            (token,) = [t[0] for t in task_actions.shell_tokens('x ' + word, lossy_words=lossy)][1:]
            with self.subTest(word=word):
                self.assertEqual(bool(lossy), token != bash, (token, bash, lossy))

    def test_pipelined_or_unconditional_cd_before_a_relative_output_is_refused(self):
        s, t = str(self.scope), self.target
        for flag in ('-q ', ''):
            download = f'curl {flag}-sS -o google-ttf.css {q(FONTS)}'
            for command in (f'cd {s} | {download}',
                            f'cd {s}; {download}',
                            f'cd {s} || {download}',
                            f'cd {s}\n{download}',
                            f'echo x | cd {s} && {download}',  # bash: cd in a subshell; zsh: current shell
                            f'cd {s} | cat && {download}',
                            f'cd {s} && cd . | {download}',
                            f'cd {self.elsewhere}; cd {s} && {download}',
                            f'true || cd {s} && {download}',  # the cd is skipped when the left side succeeds
                            f'ls {s} || cd {s} && {download}',
                            f'false && cd {s}; {download}'):
                with self.subTest(command=command):
                    shape = self.shape(command, self.elsewhere)
                    self.assertTrue(shape.get('error'), shape)
                    self.f.assertGate(2, command, cwd=self.elsewhere)
        self.assertFalse((self.elsewhere / 'google-ttf.css').exists())
        # An absolute output does not depend on the working directory.
        for command in (f'cd {self.elsewhere} | curl -q -sS -o {q(t)} {q(FONTS)}', f'cd {s}; curl -q -sS -o {q(t)} {q(FONTS)}'):
            with self.subTest(command=command):
                self.assertEqual(self.shape(command, self.elsewhere)['paths'], [t])
                self.f.assertGate(0, command, cwd=self.elsewhere)

    def test_cd_joined_by_and_still_resolves_a_relative_output(self):
        s = str(self.scope)
        (self.scope / 'sub').mkdir()
        for command in (f'cd {s} && curl -q -sS -o google-ttf.css {q(FONTS)}',
                        f'cd {s} && cd sub && curl -q -sS -o google-ttf.css {q(FONTS)}',
                        f'cd {s} &&\ncurl -q -sS -o google-ttf.css {q(FONTS)}'):
            with self.subTest(command=command):
                shape = self.shape(command, self.elsewhere)
                self.assertFalse(shape.get('error'), shape)
                self.assertEqual(shape['fallback_paths'], [], shape)
                self.f.assertGate(0, command, cwd=self.elsewhere)
        # curl after a joined cd stays resolved even when a later || follows it.
        command = f'cd {s} && false || curl -q -sS -o google-ttf.css {q(FONTS)}'
        self.assertEqual(self.shape(command, self.elsewhere)['paths'], [self.target])
        self.f.assertGate(0, command, cwd=self.elsewhere)
        # The same shape one directory out of scope is still refused.
        self.f.assertGate(2, f'cd {self.elsewhere} && curl -q -sS -o google-ttf.css {q(FONTS)}', cwd=self.outside)

    def test_binding_and_task_scope_are_still_required(self):
        command = f'curl -sS -o {q(self.target)} {q(FONTS)}'
        # A Task scoped elsewhere cannot authorize the download.
        for p in (self.ws / 'sessions/one/tasks').glob('*/*.json'):
            data = json.loads(p.read_text())
            data['scope_paths'] = [str(self.elsewhere)]
            fixture.write(p, data)
        self.f.assertGate(2, command, cwd=self.outside)
        self.f.assertGate(2, f'CCP_TASK_ID=curl1866 {command}', cwd=self.outside)


if __name__ == '__main__':
    unittest.main()
