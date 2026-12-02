# video_download.playwright_manager
"""Chrome CDP connection and Playwright browser management."""
import os
from typing import Optional

try:
    from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright
except ImportError:
    raise ImportError("playwright not installed. Run: pip install playwright && playwright install chromium")

from .exceptions import ChromeConnectionError


class PlaywrightManager:
    """Manages Playwright browser lifecycle.

    Supports two modes:
      - CDP mode: connect_over_cdp to an existing Chrome (desktop)
      - Headless mode: launch Chromium with storage_state (NAS Docker)
    Mode is determined by constructor args or environment variables:
      - CHROME_CDP_URL: if set, use CDP mode
      - DOUYIN_STATE_FILE: if set, use headless mode with this storage_state
    """

    DEFAULT_CDP_URL = "http://localhost:9222"
    DEFAULT_STATE_FILE = os.environ.get(
        "DOUYIN_STATE_FILE",
        "/opt/data/video_download/douyin_state.json",
    )
    UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

    STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
window.chrome = {runtime: {}};
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
"""

    def __init__(
        self,
        cdp_url: Optional[str] = None,
        state_file: Optional[str] = None,
        headless: bool = False,
    ):
        self._cdp_url = cdp_url or os.environ.get("CHROME_CDP_URL")
        self._state_file = state_file or self.DEFAULT_STATE_FILE
        self._headless = headless or (not self._cdp_url and os.path.exists(self._state_file))
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._owns_context = False

    @property
    def mode(self) -> str:
        if self._cdp_url:
            return "cdp"
        if self._headless or os.path.exists(self._state_file):
            return "headless"
        return "cdp"

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()

    async def connect(self):
        self._playwright = await async_playwright().start()
        try:
            if self.mode == "cdp":
                await self._connect_cdp()
            else:
                await self._connect_headless()
        except Exception as e:
            if self.mode == "cdp":
                raise ChromeConnectionError(f"CDP connect failed at {self._cdp_url}: {e}")
            raise ChromeConnectionError(f"Headless launch failed: {e}")

    async def _connect_cdp(self):
        self._browser = await self._playwright.chromium.connect_over_cdp(self._cdp_url)
        if self._browser.contexts:
            self._context = self._browser.contexts[0]
            self._owns_context = False
        else:
            self._context = await self._browser.new_context()
            self._owns_context = True

    async def _connect_headless(self):
        import glob
        browser_paths = glob.glob('/opt/hermes/.playwright/chromium_*/chrome-headless-shell-linux64/chrome-headless-shell')
        executable_path = browser_paths[0] if browser_paths else None
        self._browser = await self._playwright.chromium.launch(
            executable_path=executable_path,
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        state_path = self._state_file if os.path.exists(self._state_file) else None
        kwargs = {"user_agent": self.UA}
        if state_path:
            kwargs["storage_state"] = state_path
        self._context = await self._browser.new_context(**kwargs)
        await self._context.add_init_script(self.STEALTH_JS)
        self._owns_context = True

    async def disconnect(self):
        if self._owns_context and self._context:
            await self._context.close()
            self._context = None
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

    @property
    def browser(self) -> Browser:
        if not self._browser:
            raise ChromeConnectionError("Not connected. Use 'async with' or call connect().")
        return self._browser

    @property
    def context(self) -> BrowserContext:
        if not self._context:
            raise ChromeConnectionError("Not connected. Use 'async with' or call connect().")
        return self._context

    async def new_page(self) -> Page:
        return await self.context.new_page()


async def test_connection(cdp_url: str = "http://localhost:9222") -> bool:
    try:
        async with PlaywrightManager(cdp_url=cdp_url) as mgr:
            return True
    except ChromeConnectionError:
        return False