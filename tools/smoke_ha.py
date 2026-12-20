"""Run inside Home Assistant's Python environment; no network/account access."""
import asyncio
import importlib
import sys

sys.path.insert(0, '/config')


async def main():
    from custom_components.nordnet.config_flow import NordnetConfigFlow
    for name in ('coordinator', 'sensor', 'portfolio', 'qr_client'):
        importlib.import_module('custom_components.nordnet.' + name)
    from homeassistant.helpers.selector import QrCodeSelector
    flow = NordnetConfigFlow()
    result = await flow.async_step_user()
    if result['data_schema']({'market': 'dk'})['market'] != 'dk':
        raise RuntimeError('Country selector validation failed')
    selector = QrCodeSelector({'data': 'https://www.nordnet.dk/', 'scale': 5})
    if selector(None) != 'https://www.nordnet.dk/':
        raise RuntimeError('QR selector validation failed')
    print('Home Assistant imports and pairing selectors: OK')


asyncio.run(main())
