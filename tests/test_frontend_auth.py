"""Behavior checks for the shared frontend auth script."""

import subprocess
import textwrap
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUTH_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "auth.js"


class TestFrontendAuthBehavior(unittest.TestCase):
    def run_auth_script(self, scenario):
        script = textwrap.dedent(
            f"""
            const assert = require('assert');
            const fs = require('fs');
            const vm = require('vm');

            let now = 1000;
            const store = {{}};
            const listeners = {{}};
            const context = {{
                console,
                localStorage: {{
                    getItem(key) {{
                        return Object.prototype.hasOwnProperty.call(store, key) ? store[key] : null;
                    }},
                    setItem(key, value) {{
                        store[key] = String(value);
                    }},
                    removeItem(key) {{
                        delete store[key];
                    }}
                }},
                document: {{
                    hidden: false,
                    addEventListener(eventName, handler) {{
                        listeners[eventName] = handler;
                    }}
                }},
                window: {{ location: {{ href: '' }} }},
                Date: {{ now: () => now }},
                setInterval: () => 1,
                clearInterval: () => undefined,
                alert: () => undefined,
                fetch: async () => {{ throw new Error('fetch should not run in this scenario'); }}
            }};
            context.globalThis = context;
            vm.createContext(context);
            vm.runInContext(fs.readFileSync({str(AUTH_JS)!r}, 'utf8'), context);

            {scenario}
            """
        )
        result = subprocess.run(
            ["node", "-e", script],
            check=False,
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
        )
        if result.returncode != 0:
            self.fail(result.stderr or result.stdout)

    def test_first_activity_after_idle_timeout_logs_out_instead_of_extending_session(self):
        self.run_auth_script(
            """
            store.authToken = 'old-token';
            store.tokenExpiresAt = String(now + 2 * 60 * 60 * 1000);
            store.lastActivity = String(now);

            assert.strictEqual(context.isLoggedIn(), true);
            now += 60 * 60 * 1000 + 1;
            listeners.click();

            setImmediate(() => {
                try {
                    assert.strictEqual(store.authToken, undefined);
                    assert.strictEqual(store.lastActivity, undefined);
                    assert.strictEqual(context.window.location.href, '/login.html');
                } catch (error) {
                    console.error(error);
                    process.exit(1);
                }
            });
            """
        )

    def test_missing_token_expiry_is_not_treated_as_logged_in(self):
        self.run_auth_script(
            """
            store.authToken = 'token-without-expiry';

            assert.strictEqual(context.isLoggedIn(), false);

            setImmediate(() => {
                try {
                    assert.strictEqual(store.authToken, undefined);
                    assert.strictEqual(context.window.location.href, '/login.html');
                } catch (error) {
                    console.error(error);
                    process.exit(1);
                }
            });
            """
        )

    def test_malformed_token_expiry_is_not_treated_as_logged_in(self):
        self.run_auth_script(
            """
            store.authToken = 'token-with-bad-expiry';
            store.tokenExpiresAt = '999999999999abc';

            assert.strictEqual(context.isLoggedIn(), false);

            setImmediate(() => {
                try {
                    assert.strictEqual(store.authToken, undefined);
                    assert.strictEqual(context.window.location.href, '/login.html');
                } catch (error) {
                    console.error(error);
                    process.exit(1);
                }
            });
            """
        )

    def test_refresh_response_after_logout_does_not_restore_auth_token(self):
        self.run_auth_script(
            """
            let releaseRefresh;
            now = 10 * 60 * 1000;
            context.fetch = () => new Promise((resolve) => {
                releaseRefresh = () => resolve({
                    ok: true,
                    json: async () => ({
                        success: true,
                        data: { token: 'new-token', expires_in: 3600 }
                    })
                });
            });

            store.authToken = 'old-token';
            store.tokenExpiresAt = String(now + 5 * 60 * 1000);
            store.lastActivity = String(now);

            context.checkSession();
            context.logout = () => undefined;
            context.window.location.href = '';
            store.authToken = undefined;
            store.tokenExpiresAt = undefined;
            store.lastActivity = undefined;
            releaseRefresh();

            setImmediate(() => {
                try {
                    assert.strictEqual(store.authToken, undefined);
                    assert.strictEqual(store.tokenExpiresAt, undefined);
                } catch (error) {
                    console.error(error);
                    process.exit(1);
                }
            });
            """
        )

    def test_missing_last_activity_starts_monitoring_for_existing_valid_sessions(self):
        self.run_auth_script(
            """
            store.authToken = 'old-session-token';
            store.tokenExpiresAt = String(now + 60 * 60 * 1000);

            assert.strictEqual(context.isLoggedIn(), true);
            assert.strictEqual(store.lastActivity, String(now));
            """
        )


if __name__ == "__main__":
    unittest.main()
