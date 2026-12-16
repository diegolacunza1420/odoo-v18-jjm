from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged('-standard', 'external')
class CurrencyTestCase(TransactionCase):

    def setUp(self):
        super(CurrencyTestCase, self).setUp()
        # Each test will check the number of rates for USD
        self.currency_usd = self.env.ref('base.USD')
        self.test_company = self.env['res.company'].create({
            'name': 'Test Company',
            'currency_id': self.currency_usd.id,
        })

    def test_live_currency_update_ecb(self):
        self.test_company.currency_provider = 'ecb'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_fta(self):
        self.test_company.currency_provider = 'fta'
        # testing Swiss Federal Tax Administration requires that Franc Suisse can be found
        # which is not the case in runbot/demo data as l10n_ch is not always installed
        self.env.ref('base.CHF').write({'active': True})
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_banxico(self):
        self.test_company.currency_provider = 'banxico'
        self.env.ref('base.MXN').write({'active': True})
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_boc(self):
        self.test_company.currency_provider = 'boc'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_xe_com(self):
        self.test_company.currency_provider = 'xe_com'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_bnr_com(self):
        self.test_company.currency_provider = 'bnr'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_srb(self):
        self.test_company.currency_provider = 'srb'
        rates_count = len(self.currency_us_rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_cbuae(self):
        self.test_company.currency_provider = 'cbuae'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_cbegy(self):
        self.test_company.currency_provider = 'cbegy'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_hmrc(self):
        self.test_company.currency_provider = 'hmrc'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_bbr(self):
        self.test_company.currency_provider = 'bbr'
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_bcrp(self):
        pen = self.env.ref('base.PEN')
        pen.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'bcrp',
            'currency_id': pen.id
        })
        pen_rates_count = len(pen.rate_ids)
        usd_rates_count = len(usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(pen.rate_ids), pen_rates_count + 1)
        self.assertEqual(pen.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)
        self.assertLess(usd.rate_ids[-1].rate, 1)

    def test_live_currency_update_banguat(self):
        gtq = self.env.ref('base.GTQ')
        gtq.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'banguat',
            'currency_id': gtq.id
        })
        gtq_rates_count = len(gtq.rate_ids)
        usd_rates_count = len(usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(gtq.rate_ids), gtq_rates_count + 1)
        self.assertEqual(gtq.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)
        self.assertLess(usd.rate_ids[-1].rate, 1)

    def test_live_currency_update_tcmb(self):
        ytl = self.env.ref('base.TRY')
        ytl.active = True
        jpy = self.env.ref('base.JPY')
        jpy.active = True
        self.test_company.write({
            'currency_provider': 'tcmb',
            'currency_id': ytl.id
        })
        rates_count = len(ytl.rate_ids)
        jpy_rates_count = len(jpy.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(ytl.rate_ids), rates_count + 1)
        self.assertEqual(len(jpy.rate_ids), jpy_rates_count + 1)
        self.assertGreater(jpy.rate_ids[-1].rate, 0.5)

    def test_live_currency_update_nbp(self):
        pln = self.env.ref('base.PLN')
        pln.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'nbp',
            'currency_id': pln.id
        })
        pln_rates_count = len(pln.rate_ids)
        usd_rates_count = len(usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(pln.rate_ids), pln_rates_count + 1)
        self.assertEqual(pln.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)

    def test_live_currency_update_bnb(self):
        self.test_company.currency_provider = 'bnb'
        usd_rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), usd_rates_count + 1)

    def test_live_currency_update_bnm(self):
        myr = self.env.ref('base.MYR')
        myr.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'bnm',
            'currency_id': myr.id
        })
        myr_rates_count = len(myr.rate_ids)
        usd_rates_count = len(usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(myr.rate_ids), myr_rates_count + 1)
        self.assertEqual(myr.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)

    def test_live_currency_update_bot(self):
        self.test_company.currency_provider = 'bot'
        self.env.ref('base.THB').write({'active': True})
        rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(self.currency_usd.rate_ids), rates_count + 1)

    def test_live_currency_update_mnb(self):
        huf = self.env.ref('base.HUF')
        huf.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'mnb',
            'currency_id': huf.id
        })
        huf_rates_count = len(huf.rate_ids)
        usd_rates_count = len(usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(huf.rate_ids), huf_rates_count + 1)
        self.assertEqual(huf.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)

    def test_live_currency_update_bsi(self):
        """Test currency rate update from Bank of Slovenia (BSI)"""
        eur = self.env.ref('base.EUR')
        eur.active = True
        usd = self.env.ref('base.USD')
        usd.active = True
        self.test_company.write({
            'currency_provider': 'bsi',
            'currency_id': eur.id
        })
        eur_rates_count = len(eur.rate_ids)
        usd_rates_count = len(self.currency_usd.rate_ids)
        res = self.test_company.update_currency_rates()
        self.assertTrue(res)
        self.assertEqual(len(eur.rate_ids), eur_rates_count + 1)
        self.assertEqual(eur.rate_ids[-1].rate, 1.0)
        self.assertEqual(len(usd.rate_ids), usd_rates_count + 1)


@tagged('post_install', '-at_install')
class TestCurrencyRateParsers(TransactionCase):

    def test_central_bank_chile_rates_from_proxy(self):
        self.env.ref('base.CLP').active = True
        self.env.ref('base.EUR').active = True
        company = self.env['res.company'].create({
            'name': 'BCCH Test Company',
            'currency_id': self.env.ref('base.CLP').id,
            'currency_provider': 'mindicador',
        })
        proxy_data = {'2026-11-20': {'USD': '1008.79'}, '2026-11-19': {'EUR': '1107.59'}}
        with patch('odoo.addons.currency_rate_live.models.res_config_settings.iap_jsonrpc', return_value=proxy_data):
            self.assertTrue(company.update_currency_rates())
        for currency, date, value in (('base.USD', '2026-11-20', 1008.79), ('base.EUR', '2026-11-19', 1107.59)):
            rate = self.env.ref(currency).rate_ids.filtered(lambda r: r.company_id == company)
            self.assertEqual(str(rate.name), date)
            self.assertAlmostEqual(rate.inverse_company_rate, value)
