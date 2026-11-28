"""
Automated test suite for TaxMate AI (runs via `python -m unittest discover -s tests -v`).
Uses an isolated temporary SQLite database so local user data is untouched.
"""

import os
import tempfile
import unittest

# Point DB to a temp file BEFORE importing application modules
_TMP_DIR = tempfile.mkdtemp(prefix='taxmate_test_')
os.environ['TAXMATE_DB_PATH'] = os.path.join(_TMP_DIR, 'test_taxmate.db')

from flask_app import app
from working.countries import COUNTRIES
from working.tax_engine import compute_tax


class TaxEngineTests(unittest.TestCase):
    def test_all_50_countries_compute_cleanly(self):
        self.assertEqual(len(COUNTRIES), 50)
        for code, c in COUNTRIES.items():
            res = compute_tax(c['default_income'], code)
            self.assertGreaterEqual(res['annual_tax'], 0.0, code)
            self.assertLessEqual(res['effective_rate'], 70.0, code)
            self.assertTrue(res['last_verified'], code)

    def test_self_employed_increases_tax_for_us_and_uk(self):
        us_sal = compute_tax(100_000, 'US', worker_type='salaried')
        us_se = compute_tax(100_000, 'US', worker_type='self_employed')
        self.assertGreater(us_se['annual_tax'], us_sal['annual_tax'])
        self.assertGreater(us_se['self_employment_tax'], 0)

        uk_sal = compute_tax(60_000, 'GB', worker_type='salaried')
        uk_se = compute_tax(60_000, 'GB', worker_type='self_employed')
        self.assertGreater(uk_se['annual_tax'], uk_sal['annual_tax'])

    def test_married_and_local_tax_toggles(self):
        single = compute_tax(150_000, 'US', filing_status='single', local_tax_pct=0.0)
        married = compute_tax(150_000, 'US', filing_status='married', local_tax_pct=0.0)
        self.assertLess(married['annual_tax'], single['annual_tax'])

        with_local = compute_tax(150_000, 'US', filing_status='single', local_tax_pct=5.0)
        self.assertGreater(with_local['annual_tax'], single['annual_tax'])
        self.assertGreater(with_local['local_tax'], 0)


class FlaskAppTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_health_pwa_and_security_headers(self):
        r = self.client.get('/health')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['countries_supported'], 50)
        self.assertEqual(r.headers.get('X-Frame-Options'), 'DENY')
        self.assertEqual(r.headers.get('X-Content-Type-Options'), 'nosniff')

        self.assertEqual(self.client.get('/favicon.ico').status_code, 200)
        self.assertEqual(self.client.get('/manifest.webmanifest').status_code, 200)
        self.assertEqual(self.client.get('/sw.js').status_code, 200)

    def test_country_isolation_duplicate_edit_bulk_delete_and_budgets(self):
        self.client.post('/api/country', json={'code': 'US'})
        r1 = self.client.post('/api/expense', json={
            'vendor': 'Target', 'date': '2026-11-28', 'category': 'Groceries',
            'total_amount': 120.0, 'gst_amount': 10.0, 'annual_income': 100_000,
        })
        self.assertEqual(r1.status_code, 200)
        eid = r1.get_json()['rows'][0]['id']

        # Duplicate blocked with 409 unless allow_duplicate=True
        r_dup = self.client.post('/api/expense', json={
            'vendor': 'Target', 'date': '2026-11-28', 'category': 'Groceries',
            'total_amount': 120.0, 'gst_amount': 10.0, 'annual_income': 100_000,
        })
        self.assertEqual(r_dup.status_code, 409)
        self.assertTrue(r_dup.get_json()['duplicate'])

        # Country isolation: GB should have 0 entries
        r_gb = self.client.post('/api/country', json={'code': 'GB'})
        self.assertEqual(len(r_gb.get_json()['dashboard']['rows']), 0)

        # Switch back to US -> inline edit
        self.client.post('/api/country', json={'code': 'US'})
        r_edit = self.client.put(f'/api/expense/{eid}', json={
            'vendor': 'Target Superstore', 'date': '2026-11-27', 'category': 'Medical',
            'total_amount': 150.0, 'gst_amount': 12.0, 'annual_income': 100_000,
        })
        self.assertEqual(r_edit.status_code, 200)
        self.assertEqual(r_edit.get_json()['entry']['vendor'], 'Target Superstore')

        # Budgets
        rb = self.client.post('/api/budgets', json={'category': 'Medical', 'monthly_limit': 500})
        self.assertEqual(rb.status_code, 200)
        self.assertEqual(rb.get_json()['limits']['Medical'], 500.0)

        # Exports (CSV & PDF)
        rcsv = self.client.get('/api/export/csv')
        self.assertEqual(rcsv.status_code, 200)
        self.assertIn(b'Target Superstore', rcsv.data)

        rpdf = self.client.get('/api/export/pdf?income=100000&filing_status=single&worker_type=self_employed')
        self.assertEqual(rpdf.status_code, 200)
        self.assertTrue(rpdf.data.startswith(b'%PDF-'))

        # Bulk delete
        rbd = self.client.post('/api/history/bulk-delete', json={'ids': [eid]})
        self.assertEqual(rbd.status_code, 200)
        self.assertEqual(rbd.get_json()['deleted'], 1)

    def test_auth_register_login_change_password_and_delete_account(self):
        c1 = app.test_client()
        c1.post('/api/country', json={'code': 'PK'})
        c1.post('/api/expense', json={
            'vendor': 'Imtiaz', 'date': '2026-11-28', 'category': 'Groceries',
            'total_amount': 5000, 'gst_amount': 500, 'annual_income': 2_400_000,
        })

        # Register migrates anonymous receipt
        reg = c1.post('/api/auth/register', json={
            'email': 'tester@example.com', 'password': 'OldPassword123!', 'name': 'Tester',
        })
        self.assertEqual(reg.status_code, 200)
        self.assertEqual(reg.get_json()['migrated_receipts'], 1)

        # Change password
        cp = c1.post('/api/auth/change-password', json={
            'current_password': 'OldPassword123!', 'new_password': 'NewPassword456!',
        })
        self.assertEqual(cp.status_code, 200)
        c1.post('/api/auth/logout')

        # Second client logs in with new password and sees migrated receipt
        c2 = app.test_client()
        c2.post('/api/country', json={'code': 'PK'})
        login = c2.post('/api/auth/login', json={
            'email': 'tester@example.com', 'password': 'NewPassword456!',
        })
        self.assertEqual(login.status_code, 200)
        self.assertEqual(len(login.get_json()['dashboard']['rows']), 1)

        # Delete account wipes user & data
        dl = c2.delete('/api/auth/account', json={'password': 'NewPassword456!'})
        self.assertEqual(dl.status_code, 200)
        login_again = c2.post('/api/auth/login', json={
            'email': 'tester@example.com', 'password': 'NewPassword456!',
        })
        self.assertEqual(login_again.status_code, 401)

    def test_oauth_routes_and_csrf_state_protection(self):
        from working.auth import upsert_oauth_user
        u1, err1 = upsert_oauth_user('oauth_user@example.com', 'OAuth Tester', provider='google')
        self.assertIsNone(err1)
        u2, err2 = upsert_oauth_user('oauth_user@example.com', 'OAuth Tester', provider='github')
        self.assertIsNone(err2)
        self.assertEqual(u1['id'], u2['id'])

        # Reject invalid/missing CSRF state on callbacks
        r_g = self.client.get('/auth/google/callback?state=bad&code=123')
        self.assertEqual(r_g.status_code, 302)
        self.assertIn('auth_error=', r_g.headers.get('Location', ''))

        r_gh = self.client.get('/auth/github/callback?state=bad&code=123')
        self.assertEqual(r_gh.status_code, 302)
        self.assertIn('auth_error=', r_gh.headers.get('Location', ''))


if __name__ == '__main__':
    unittest.main()
