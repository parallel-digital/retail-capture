import unittest
import shutil
from unittest.mock import AsyncMock, patch

from page_data import _brand_from_title, _enrich_pdp, _enrich_result, _money, _number, _page_key, extract_page_data

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


class TestParsing(unittest.TestCase):
    def test_money(self):
        self.assertEqual(_money('$29.99'), 29.99)
        self.assertEqual(_money('$1,249.00'), 1249.0)
        self.assertIsNone(_money(None))

    def test_number(self):
        self.assertEqual(_number('4.6 out of 5 stars'), 4.6)
        self.assertEqual(_number('1,248'), 1248.0)

    def test_deal_discount_and_result_key(self):
        row = {
            'account': 'REEKON', 'retailer': 'Amazon', 'page_type': 'deal_page',
            'name': 'Black Friday Tools', 'url': 'https://www.amazon.com/blackfriday'
        }
        item = {
            'deal_rank': 1, 'position': 1, 'asin': 'B012345678',
            'title': 'Cobra Test Product', 'price': 79.99, 'list_price': 99.99,
            'visible_text': 'Black Friday Deal 4.5 out of 5 stars (1.2K)'
        }
        enriched = _enrich_result(item, row, _page_key(row))
        self.assertEqual(enriched['brand'], 'Cobra')
        self.assertEqual(enriched['discount_pct'], 20.0)
        self.assertEqual(enriched['rating'], 4.5)
        self.assertEqual(enriched['review_count'], 1200)
        self.assertTrue(enriched['result_key'].endswith('|b012345678'))
        self.assertIn('Black Friday Deal', enriched['badges'])

    def test_unknown_brand_stays_null(self):
        self.assertIsNone(_brand_from_title('Unknown Maker Product'))

    def test_seller_availability_cleanup_and_provenance(self):
        item = _enrich_pdp({
            'asin': 'B012345678', 'title': 'Unknown Product', 'brand': None,
            'availability': 'In Stock {"isInternal":false,"message":"ignored"}',
            'buy_box_seller': 'Sold by Amazon Resale and Fulfilled by Amazon.',
            'price_text': '$60.00', 'rating_text': '4.4 out of 5 stars',
            'review_count_text': '598 ratings', 'prime': None,
        }, 'page')
        self.assertIsNone(item['brand'])
        self.assertEqual(item['availability'], 'In Stock')
        self.assertEqual(item['offer']['seller'], 'Amazon Resale')
        self.assertEqual(item['offer']['fulfillment'], 'Amazon')
        self.assertEqual(item['offer']['seller_text'], 'Sold by Amazon Resale and Fulfilled by Amazon.')
        self.assertEqual((item['price'], item['rating'], item['review_count']), (60.0, 4.4, 598))
        self.assertIsNone(item['prime'])
        self.assertIn('offer.prime', item['quality']['missing_fields'])
        self.assertIn('brand', item['quality']['missing_fields'])
        self.assertNotIn('brand', item['quality']['field_source'])
        self.assertEqual(item['quality']['field_source']['offer.availability'], '#availability')
        self.assertEqual(item['quality']['field_source']['offer.seller'], 'buy box seller')
        self.assertEqual(item['quality']['field_source']['offer.fulfillment'], 'buy box fulfillment')
        self.assertEqual(item['quality']['field_source']['offer.seller_text'], 'buy box')

    def test_title_requires_matching_manufacturer_evidence(self):
        def product(title, manufacturer=None):
            specs = [{'name': 'Manufacturer', 'value': manufacturer}] if manufacturer else []
            return _enrich_pdp({'title': title, 'specifications': specs}, 'page')

        item = product('Acme Audio Stereo', 'Acme Audio')
        self.assertEqual(item['brand'], 'Acme Audio')
        self.assertEqual(item['quality']['field_source']['brand'], 'title and product details Manufacturer')
        for title, manufacturer in [('Cobra Stereo', None), ('Acmeology Stereo', 'Acme'),
                                    ('Another Stereo', 'Acme')]:
            with self.subTest(title=title):
                self.assertIsNone(product(title, manufacturer)['brand'])

    def test_seller_domain_and_compact_review_count(self):
        item = _enrich_pdp({
            'buy_box_seller': 'Sold by Example.com, and Fulfilled by Amazon.com.',
            'review_count_text': '1.2K ratings',
        }, 'page')
        self.assertEqual(item['offer']['seller'], 'Example.com')
        self.assertEqual(item['offer']['fulfillment'], 'Amazon.com')
        self.assertEqual(item['review_count'], 1200)


@unittest.skipUnless(async_playwright, 'Playwright is not installed')
class TestPdpDOM(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playwright = await async_playwright().start()
        try:
            executable = shutil.which('chromium') or shutil.which('google-chrome')
            self.browser = await self.playwright.chromium.launch(
                headless=True, **({'executable_path': executable} if executable else {}))
        except Exception as exc:
            await self.playwright.stop()
            self.skipTest(f'Chromium unavailable: {exc}')
        self.page = await self.browser.new_page()

    async def asyncTearDown(self):
        await self.browser.close()
        await self.playwright.stop()

    async def extract(self, html):
        await self.page.set_content(html)
        return await extract_page_data(self.page, {
            'account': 'test', 'retailer': 'Amazon', 'page_type': 'pdp',
            'url': 'https://www.amazon.com/dp/B012345678', 'name': 'fixture',
        }, '2026-01-01')

    async def test_complete_pdp_evidence(self):
        payload = await self.extract('''
          <link rel="canonical" href="https://www.amazon.com/dp/B012345678">
          <script type="application/ld+json">{"@type":"Product","brand":{"name":"Structured Brand"}}</script>
          <span id="productTitle">Example stereo</span><a id="bylineInfo">Visit the Example Audio Store</a>
          <div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">$60.00</span></span>
            <span class="a-text-price"><span class="a-offscreen">$100.00</span></span></div>
          <span id="acrPopover">4.4 out of 5 stars</span><span id="acrCustomerReviewText">598 ratings</span>
          <div id="availability">In Stock <script>{"isInternal":false}</script></div>
          <div id="merchant-info">Sold by Amazon Resale and Fulfilled by Amazon.</div>
          <div id="couponText">Save $5</div><div id="deliveryBlockMessage">Free delivery Friday</div>
          <div id="feature-bullets"><ul><li><span class="a-list-item">Bluetooth</span></li>
            <li><span class="a-list-item">USB input</span></li></ul></div>
          <table id="productDetails_techSpec_section_1">
            <tr><th>Model Number</th><td>MVH-S110BT</td></tr>
            <tr><th>Best Sellers Rank</th><td>#5 in Car Audio</td></tr></table>
          <div id="altImages"><ul><li><img src="https://example.com/image.jpg"></li>
            <li><img src="https://example.com/thumb.jpg" data-a-dynamic-image='{"https://example.com/large.jpg":[500,500]}'></li>
            <li><img src="https://example.com/fallback.jpg" data-a-dynamic-image="{broken"></li>
            <li class="videoThumbnail"><img src="https://example.com/video.jpg"></li></ul></div>
          <div id="aplus"></div><div id="aplusBrandStory_feature_div"></div>
          <div id="acBadge_feature_div"><span class="a-badge-text">Best Seller</span></div>
          <div id="wayfinding-breadcrumbs_feature_div"><ul><li><a>Electronics</a></li></ul></div>
          <table id="histogramTable"><tr><td>5 star</td><td>75%</td></tr></table>
          <div id="twister"><div data-defaultasin="B000000001"></div><div data-defaultasin="B012345678"></div></div>
          <a href="/dp/B999999999">unrelated recommendation</a>
        ''')
        product = payload['product']
        self.assertEqual(payload['schema_version'], '1.3')
        self.assertEqual(product['brand'], 'Example Audio')
        self.assertEqual(product['quality']['field_source']['brand'], '#bylineInfo')
        self.assertEqual(product['offer']['discount_pct'], 40.0)
        self.assertEqual(product['availability'], 'In Stock')
        self.assertEqual(product['offer']['delivery'], 'Free delivery Friday')
        self.assertEqual(product['content']['bullet_points'], ['Bluetooth', 'USB input'])
        self.assertEqual(product['content']['image_urls'], [
            'https://example.com/image.jpg', 'https://example.com/large.jpg', 'https://example.com/fallback.jpg'])
        self.assertEqual(product['content']['video_count'], 1)
        self.assertTrue(product['content']['aplus_present'])
        self.assertTrue(product['content']['brand_story_present'])
        self.assertEqual(product['specifications']['model'], 'MVH-S110BT')
        self.assertEqual(product['merchandising']['best_sellers_rank'], ['#5 in Car Audio'])
        self.assertEqual(product['merchandising']['rating_distribution'], [{'stars': 5, 'percent': 75}])
        self.assertEqual(product['merchandising']['related_asins'], ['B000000001'])

    async def test_observed_pioneer_payload(self):
        payload = await self.extract('''
          <span id="productTitle">Pioneer MVH-S110BT</span>
          <table id="productDetails_techSpec_section_1">
            <tr><th>Brand</th><td>Pioneer</td></tr></table>
          <div id="availability">In Stock <script>{"isInternal":false}</script></div>
          <div id="merchant-info">Sold by Amazon Resale and Fulfilled by Amazon.</div>
        ''')
        product = payload['product']
        self.assertEqual(product['brand'], 'Pioneer')
        self.assertEqual(product['quality']['field_source']['brand'], 'product details Brand')
        self.assertEqual(product['availability'], 'In Stock')
        self.assertEqual(product['offer']['seller'], 'Amazon Resale')
        self.assertEqual(product['offer']['fulfillment'], 'Amazon')

    async def test_detail_bullets_brand_and_unknown_brand(self):
        payload = await self.extract('''
          <span id="productTitle">Example Item</span>
          <div id="detailBullets_feature_div"><ul><li>
            <span class="a-text-bold">Brand : </span><span>Example Audio</span>
          </li></ul></div>
        ''')
        self.assertEqual(payload['product']['brand'], 'Example Audio')
        self.assertEqual(payload['product']['quality']['field_source']['brand'], 'product details Brand')
        payload = await self.extract('<span id="productTitle">Unknown Maker Product</span>')
        self.assertIsNone(payload['product']['brand'])
        self.assertIn('brand', payload['product']['quality']['missing_fields'])

    async def test_sparse_pdp_and_structured_brand(self):
        payload = await self.extract('''
          <script type="application/ld+json">{"@type":"Product","brand":{"name":"Acme"}}</script>
          <span id="productTitle">A product</span>
          <div id="feature-bullets"></div><div id="twister"></div>
          <div id="merchant-info">Ships from Warehouse Inc</div>
        ''')
        product = payload['product']
        self.assertEqual(product['brand'], 'Acme')
        self.assertEqual(product['quality']['field_source']['brand'], 'JSON-LD Product.brand')
        self.assertEqual(product['offer']['fulfillment'], 'Warehouse Inc')
        self.assertIsNone(product['offer']['seller'])
        self.assertIsNone(product['prime'])
        self.assertIsNone(product['content']['video_present'])
        self.assertIsNone(product['content']['aplus_present'])
        self.assertIsNone(product['content']['image_urls'])
        self.assertEqual(product['content']['bullet_points'], [])
        self.assertEqual(product['merchandising']['related_asins'], [])
        self.assertIn('offer.seller', product['quality']['missing_fields'])


class TestNonPdpRegression(unittest.IsolatedAsyncioTestCase):
    async def test_existing_amazon_page_types_keep_schema(self):
        for page_type, collection in [('search', 'results'), ('bestsellers', 'items'), ('deal_page', 'deals')]:
            with self.subTest(page_type=page_type):
                page = unittest.mock.Mock()
                page.url = 'https://www.amazon.com/'
                page.title = AsyncMock(return_value='Amazon')
                card = {'asin': 'B012345678', 'title': 'Cobra Example Product',
                        'visible_text': '4.5 out of 5 stars (100)',
                        'price_text': '$60.00', 'deal_price_text': '$60.00'}
                page.evaluate = AsyncMock(return_value=[dict(card)])
                row = {'retailer': 'Amazon', 'page_type': page_type, 'url': page.url}
                with patch('page_data._scan_deal_grid', new=AsyncMock(return_value=([dict(card)], True))):
                    payload = await extract_page_data(page, row, 'now')
                self.assertEqual(payload['schema_version'], '1.2')
                self.assertEqual(len(payload[collection]), 1)
                self.assertEqual(payload[collection][0]['brand'], 'Cobra')
                self.assertEqual(payload[collection][0]['rating'], 4.5)
                self.assertNotIn('product', payload)


if __name__ == '__main__':
    unittest.main()
