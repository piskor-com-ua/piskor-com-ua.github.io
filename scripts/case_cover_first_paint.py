"""Inline a compact cover and first-paint assets on individually reviewed cases."""
from base64 import b64decode
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
from html import escape, unescape
from io import BytesIO
from pathlib import Path
import re
from struct import pack_into, unpack_from
from urllib.parse import urlsplit

import brotli
from PIL import Image

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from first_paint import generated_root
from interior_first_paint import embed_critical_asset
from mobile_lcp_cover_delivery import _attributes, _cover_tags, _replace_attribute


COVER_SIZE = (672, 544)
GEOMETRY = '.project-cover img{width:100%;height:min(72vw,730px);object-fit:cover;object-position:center 58%}'


@dataclass(frozen=True)
class CaseCover:
    cover: str
    marker: str
    quality: int
    max_bytes: int
    inline_header_logo: bool = False
    image_decoding: str = 'sync'
    size: tuple[int, int] = COVER_SIZE
    mobile_width: int = 420
    sizes: str = '89vw'
    frame_css: str = GEOMETRY
    native_source: str | None = None

    @property
    def cover_media(self):
        return f'(width <= {self.mobile_width}px) and (resolution <= 1.75dppx)'

    @property
    def original_media(self):
        return f'(width <= 700px) and ((width > {self.mobile_width}px) or (resolution > 1.75dppx))'


CASES = {
    Path('en/portfolio/2021/vasha-terasa-showroom/index.html'): CaseCover(
        '/assets/portfolio/vasha-terasa-showroom/vasha-terasa-hall-01-1440.webp',
        'data-vasha-compact-cover',
        quality=34,
        max_bytes=12_000,
    ),
    Path('en/portfolio/2022/shingle-house-pidriasne/index.html'): CaseCover(
        '/assets/portfolio/shingle-house-pidriasne/house-garden-day-1440.webp',
        'data-shingle-inline-cover',
        quality=36,
        max_bytes=10_000,
        inline_header_logo=True,
        image_decoding='async',
        size=(640, 320),
        # The original 640w candidate covers (413 - 48) CSS px at 1.75 DPR.
        mobile_width=413,
        sizes='calc(100vw - 48px)',
        frame_css='.project-cover img{object-position:center;aspect-ratio:2/1;height:auto}',
        native_source='/assets/portfolio/shingle-house-pidriasne/house-garden-day-2200.webp',
    ),
    Path('en/portfolio/2024/fitme-fitness-club/index.html'): CaseCover(
        '/assets/portfolio/fitme-fitness-club/fitme-fitness-club-03-1440.webp',
        'data-fitme-inline-cover',
        quality=40,
        max_bytes=13_200,
        inline_header_logo=True,
        # Keep the first frame eligible to paint while its embedded images decode.
        image_decoding='async',
    ),
    Path('portfolio/2026/briukhovychi-house/index.html'): CaseCover(
        '/assets/portfolio/briukhovychi-house/living-1440.webp',
        'data-briukhovychi-uk-inline-cover',
        quality=29,
        max_bytes=9_000,
        image_decoding='async',
    ),
    Path('en/portfolio/2026/briukhovychi-house/index.html'): CaseCover(
        '/assets/portfolio/briukhovychi-house/living-1440.webp',
        'data-briukhovychi-inline-cover',
        quality=30,
        max_bytes=9_000,
        image_decoding='async',
    ),
}
LOGO = 'assets/responsive/piskor-logo.webp'
LOGO_IMAGE = re.compile(r'(<img\b[^>]*\bsrc="/assets/piskor-logo\.png\?v=[a-f0-9]+"[^>]*)(>)')
FAVICON_PNG = 'assets/favicon-32.png'
FAVICON_ICO = re.compile(r'(<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any")>')
DESKTOP_ICON_MEDIA = '(min-width: 701px)'
VIEWPORT = re.compile(r'<meta name="viewport"[^>]*>')
FONT_URI = re.compile(r'data:font/woff2;base64,[A-Za-z0-9+/=]+')
def _visible_frame_media(max_width):
    cover = f'(390px <= width <= {max_width}px) and (resolution: 1.75dppx) and (scripting: enabled)'
    preload = (f'(width <= 700px) and ((width < 390px) or (width > {max_width}px) or '
               '(resolution < 1.75dppx) or (resolution > 1.75dppx) or (not (scripting: enabled)))')
    return cover, preload


VISIBLE_FRAME_MEDIA, VISIBLE_FRAME_PRELOAD_MEDIA = _visible_frame_media(413)
VISIBLE_FRAME_PNG_SHA = '9efda01b649597da4f7985c34681e697421c114bf238732e0ed9f464bec873d3'
VISIBLE_FRAME_ICO_SHA = '9b421218f6e0210a30ce30735c70cad51790ef8cbdc6eb22d4345fa0577576f3'


@dataclass(frozen=True)
class VisibleFrame:
    marker: str
    native_sizes: str
    native_avif: str
    native_sha: str
    native_width: int
    fallback_url: str
    fallback_size: tuple[int, int]
    master: str
    master_sha: str
    master_size: tuple[int, int]
    crop_size: tuple[int, int]
    crop_sha: str
    quality: int = 52
    subsampling: str = '4:4:4'
    max_width: int = 413
    # These sources cover the narrow-screen range, including
    # devices with fractional DPR. Larger screens keep the full source set.
    min_width: int | None = None
    decoding: str | None = None

    @property
    def media(self):
        if self.min_width is None:
            return _visible_frame_media(self.max_width)
        return (f'({self.min_width}px <= width <= {self.max_width}px) and (resolution <= 1.75dppx)',
                f'(width <= 700px) and ((width < {self.min_width}px) or (width > {self.max_width}px) or (resolution > 1.75dppx))')


MARKOSOLI_VAULT_UK_PAGE = Path('portfolio/2024/markosoli-vault-store/index.html')
MARKOSOLI_VAULT_AVIF_SHA = '55c3263e4964a6c14240de92ae93e86782af1852b70348ff97c42cc45fc62a18'
GLOSS_FRAME = VisibleFrame(
    marker='data-gloss-inline-cover',
    native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(47.985459vw, 486.51924px))',
    native_avif='assets/responsive/case-cover/portfolio/gloss-nail-bar-lviv/gloss-nail-bar-lviv-01-640.avif',
    native_sha='7fd1752353d5b34828f4368ac6e99b486d1d987d8d8d35dd01e32a6dd94324ab',
    native_width=640,
    fallback_url='/assets/portfolio/gloss-nail-bar-lviv/gloss-nail-bar-lviv-01-1440.webp?v=22f0f3037870',
    fallback_size=(1440, 2160),
    master='assets/portfolio/gloss-nail-bar-lviv/gloss-nail-bar-lviv-01-2200.webp',
    master_sha='0cb98a541ded8209808ac0cf106773daf89b27785a8262a2260f80d51ae149ec',
    master_size=(2200, 3301),
    crop_size=(640, 528),
    crop_sha='768545124b6c9d1c4c0fb1ea73e25cda9232ec79353117c9976ec03ef59888d3',
)
# The visible part of the upright Vienna photo is at most 640 × 543.
# Keep extra height around the original 58% focus for narrower screens.
VIENNA_FRAME = VisibleFrame(
    marker='data-vienna-inline-cover',
    native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(48vw, 486.66667px))',
    native_avif='assets/responsive/case-cover/portfolio/vienna-classic-apartment/view-16-640.avif',
    native_sha='40b68a506064d8fdc19ba61fda0dd83c13722aff7b3fcdf13d68b48d3313e17c',
    native_width=640,
    fallback_url='/assets/portfolio/vienna-classic-apartment/view-16-1440.webp?v=2fbe10f2349a',
    fallback_size=(1440, 2160),
    master='assets/portfolio/vienna-classic-apartment/view-16-2200.webp',
    master_sha='fd2d9fc6826d151f6f812a28f039afd66d56a114b2edf5041e7880b7eea4a45b',
    master_size=(1968, 2952),
    crop_size=(640, 560),
    crop_sha='2115d62347313e4603155f8aaf294379040142fc9d39c9f2bb0b9dd97fe9ab5e',
    quality=36, subsampling='4:2:0', min_width=320,
)
ROKSOLIANY_FRAME = VisibleFrame(
    marker='data-roksoliany-inline-cover',
    native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))',
    native_avif='assets/responsive/case-cover/portfolio/roksoliany-apartment/roksoliany-apartment-01-768.avif',
    native_sha='cfbe5f378304b8e34f6285d0c1070efe33f3dbe96ab88a7884c908b2aca1e4cf',
    native_width=768,
    fallback_url='/assets/portfolio/roksoliany-apartment/roksoliany-apartment-01-1440.webp?v=d6b2a80af98a',
    fallback_size=(1080, 810),
    master='assets/portfolio/roksoliany-apartment/roksoliany-apartment-01-1440.webp',
    master_sha='d6b2a80af98a56ebfd5cccb3fa8d82c8d40ec589c0ecbed1eb5002bc3dd738a3',
    master_size=(1080, 810),
    crop_size=(768, 576),
    crop_sha='e269b99bc28ac8313e9bfb421ab9fab08352908d39c18b8fc75a467c542a14e8',
    quality=40, subsampling='4:2:0', min_width=320, max_width=420, decoding='async',
)


# At 320–420 CSS px the shared 72vw cover shows at most 651 × 529.2
# device pixels at 1.75 dppx. Keep horizontal overscan for object-fit.
def _project_frame_2025(slug, image, *, native_sha, fallback_version, master_sha, crop_sha,
                        quality, master_size=(2200, 1650), fallback_height=1080,
                        ratio='96vw, 973.33333px'):
    base = f'portfolio/{slug}/{image}'
    return VisibleFrame(
        marker=f'data-{slug}-inline-cover',
        native_sizes=f'(max-width: 700px) max(calc(100vw - 48px), min({ratio}))',
        native_avif=f'assets/responsive/case-cover/{base}-768.avif',
        native_sha=native_sha, native_width=768,
        fallback_url=f'/assets/{base}-1440.webp?v={fallback_version}',
        fallback_size=(1440, fallback_height),
        master=f'assets/{base}-2200.webp', master_sha=master_sha, master_size=master_size,
        crop_size=(656, 530), crop_sha=crop_sha, quality=quality, subsampling='4:2:0',
        min_width=320, max_width=420, decoding='async',
    )


FRAMES_2025 = (
    _project_frame_2025(
        'continental-apartment', 'continental-apartment-01',
        native_sha='b96566b6d017a0028905ade2f2fba474fbb874eac3f3edb13623960ce374616e',
        fallback_version='a47d9bef1f68',
        master_sha='ea20912fb350a45a7178ef664025f82fc67000eb73adc1b5c4cfc23c625cf038',
        crop_sha='04855ffcfe26c5bf6a31f3d61a2dec9fe5ab33570605e37072e6c50497c07014',
        quality=48,
    ),
    _project_frame_2025(
        'franka-apartment', 'franka-apartment-01',
        native_sha='329ee62385ff8ba2beab4e682ac382e9160f71c1f03da624b191c1ef8a4e6a64',
        fallback_version='6e85bb6798ac',
        master_sha='b899e1c6d29e1ec34c1cce7d83b5315955841a2611fc923817548ce6a48fa180',
        crop_sha='92ecb880fd08cac46040e7a6d7c35102c7c282b6aa13f3f8c3a2b808ada49e86',
        quality=48,
    ),
    _project_frame_2025(
        'gogolya-apartment', 'gogolya-apartment-01',
        native_sha='a759251571370edcd70b2a54015014d915d31becd5a263e2e4c58bbb2136b001',
        fallback_version='93e9d070f779',
        master_sha='078ad5ac5418b3b204be3ed69be27cadadb980fadab64e356cf440159d4d299c',
        crop_sha='577a1564467371ebe31f35b437d3e8f36d70b5556810f8ff0608edf2d69ad45e',
        quality=38,
    ),
    _project_frame_2025(
        'lviv-apartment', 'bedroom',
        native_sha='e7897a3a7436b6f36f52cbd8755cf389ed366a241d6eab9384a413e27a5e6cb0',
        fallback_version='e4e07dbc950d',
        master_sha='58eeb4520889787119979d96f083ed335b1ba7dbb01df0943f7d9738ed8f0580',
        crop_sha='78e5959f973e6fb1d1aae708c180c153829b9b978862bdc36c2b27a06da685f2',
        quality=36, master_size=(2200, 1556), fallback_height=1018, ratio='101.79949vw, 1032.1337px',
    ),
    _project_frame_2025(
        'neoclassic-apartment', 'neoclassic-apartment-01',
        native_sha='16e484ac3211764d2a5ef0a26255f3745cd9cf2ed9b165aa64551d4885516e31',
        fallback_version='12c38601b159',
        master_sha='a060392c42e49b87cf50d5b26e3974af7cc8a33595825ad2a0428a71a835b1e5',
        crop_sha='298c97b371d4d958213a7ae8021cc70ebb5e98a141c572ec1b8dcbc6d6de0015',
        quality=40, master_size=(2000, 1500),
    ),
    _project_frame_2025(
        'vesteros-house', 'vesteros-house-03',
        native_sha='6626f7e2aa0b65d8843c67564b44e17f17ced154415aadf0d748f3b1c4335626',
        fallback_version='b10a337c3427',
        master_sha='8887a1e102b370a513228983ebf5e36608d8786234d1ff95d6b5bcbc5879e13f',
        crop_sha='3fa83b63bda9392c8a42cdcf73784d8f9d1090806cb786258e821f5a55b9be05',
        quality=34,
    ),
    _project_frame_2025(
        'zamartynivska-apartment', 'zamartynivska-apartment-01',
        native_sha='ecfca25b6e204ce1ca219ed85977df0a98cdf79641f2c1acdf7dfe217e7c526f',
        fallback_version='cfc6a8c94a26',
        master_sha='183b536fbecb4f9029a44ba837f468cd3a339c6ebcc671946862fa4020aa5f71',
        crop_sha='894151499d8dafead56abf198bf301ecb1c3478abca1f873ff6cdc26d11d377f',
        quality=46,
    ),
)
VISIBLE_FRAMES = {
    **{Path(prefix, 'portfolio', '2025', Path(frame.master).parent.name, 'index.html'): frame
       for frame in FRAMES_2025 for prefix in ('', 'en')},
    Path('portfolio/2026/vienna-classic-apartment/index.html'): replace(
        VIENNA_FRAME, marker='data-vienna-uk-inline-cover', quality=32,
        crop_sha='6e74ac3584bb98666fde522a9a4ff70ff30af94a2d81fb40b7b8b9c890f74079'),
    Path('en/portfolio/2026/vienna-classic-apartment/index.html'): VIENNA_FRAME,
    Path('portfolio/2026/roksoliany-apartment/index.html'): ROKSOLIANY_FRAME,
    Path('en/portfolio/2026/roksoliany-apartment/index.html'): ROKSOLIANY_FRAME,
    Path('en/portfolio/2026/gloss-nail-bar-lviv/index.html'): GLOSS_FRAME,
    Path('portfolio/2026/gloss-nail-bar-lviv/index.html'): replace(
        GLOSS_FRAME, marker='data-gloss-uk-inline-cover', min_width=380, quality=40, subsampling='4:2:0',
        crop_sha='3ea3297b399cf3ea12559e91334b16724a9e936df6fc24d51dcaff185bc16bd0'),
    MARKOSOLI_VAULT_UK_PAGE: VisibleFrame(
        marker='data-markosoli-vault-uk-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))',
        native_avif='assets/responsive/case-cover/portfolio/markosoli-vault-store/markosoli-vault-store-01-768.avif',
        native_sha=MARKOSOLI_VAULT_AVIF_SHA,
        native_width=768,
        fallback_url='/assets/portfolio/markosoli-vault-store/markosoli-vault-store-01-1440.webp?v=c7f8336fc8da',
        fallback_size=(1440, 1080),
        master='assets/portfolio/markosoli-vault-store/markosoli-vault-store-01-2200.webp',
        master_sha='d0ddfedd0d3cd36acec96454e720ba885cb0818ab65b6441741ecaf9c3281c8a',
        master_size=(2200, 1650),
        crop_size=(768, 576),
        crop_sha=MARKOSOLI_VAULT_AVIF_SHA,
    ),
    Path('en/portfolio/2023/private-house-briukhovychi/index.html'): VisibleFrame(
        marker='data-briukhovychi-private-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(128.80156vw, 1305.9047px))',
        native_avif='assets/responsive/case-cover/portfolio/nevelychuka/nevelychuka-01-960.avif',
        native_sha='660f68cf6ffba607b3bd01008ccf20210c37e53b0e74c63abd7087efb0c45f57',
        native_width=960,
        fallback_url='/assets/portfolio/nevelychuka/nevelychuka-01-1440.webp?v=9eb0701771b3',
        fallback_size=(1440, 805),
        master='assets/portfolio/nevelychuka/nevelychuka-01-2200.webp',
        master_sha='46a612aba4d2bcf98fc05eaba58ff4f2c6f52a41c85458165380e537dce2d75b',
        master_size=(1839, 1028),
        crop_size=(650, 528),
        crop_sha='d6f546626074066b53946ca9318da52dac65458b4f4b92ca2d4c403077b4f44d',
    ),
    Path('en/portfolio/2023/two-storey-house-briukhovychi/index.html'): VisibleFrame(
        marker='data-two-storey-briukhovychi-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))',
        native_avif='assets/responsive/case-cover/portfolio/two-storey-house-briukhovychi/two-storey-house-briukhovychi-01-768.avif',
        native_sha='b14e94c2bfc900cc44c5a2ec8a55109eb2341522186d5d4eb33dbe2bcfa557ee',
        native_width=768,
        fallback_url='/assets/portfolio/two-storey-house-briukhovychi/two-storey-house-briukhovychi-01-1440.webp?v=a07651caeb74',
        fallback_size=(1440, 1080),
        master='assets/portfolio/two-storey-house-briukhovychi/two-storey-house-briukhovychi-01-2200.webp',
        master_sha='f7576dbb6af4517f88437c38ebfd5afafa934a6bd1d4b38b0dd7d001ec3c9628',
        master_size=(2200, 1650),
        crop_size=(650, 528),
        crop_sha='02dca90273854584c0fe02aec638c80fffb015dfe266b6fe878b9bfb35ab26c5',
        quality=54,
    ),
    Path('en/portfolio/2023/avalon-flex-apartment/index.html'): VisibleFrame(
        marker='data-avalon-flex-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))',
        native_avif='assets/responsive/case-cover/portfolio/avalon-flex-apartment/avalon-flex-apartment-01-768.avif',
        native_sha='dacffee46d6d4cd62fa17f4ef52247f349d8d6ff41fa309331810525ae0fc205',
        native_width=768,
        fallback_url='/assets/portfolio/avalon-flex-apartment/avalon-flex-apartment-01-1440.webp?v=b549ad83050a',
        fallback_size=(1440, 1080),
        master='assets/portfolio/avalon-flex-apartment/avalon-flex-apartment-01-2200.webp',
        master_sha='4cf7589b16d590267d60fb35b7ba697398c478eb3329d874a737ac9eb1a0ec2c',
        master_size=(2200, 1650),
        crop_size=(650, 528),
        crop_sha='398141ccac65066853f16cf4590eb68feeb2d148e34c885d8bd91d00feb646da',
        quality=54,
        subsampling='4:2:0',
    ),
}
BERLOHA_PAGE = Path('en/portfolio/2021/berloha-lounge-bar-lviv/index.html')
BERLOHA_GEOMETRY = '.berloha-lounge-bar-lviv-page .project-cover img{aspect-ratio:1400/796;height:auto;object-position:center}'
BERLOHA_MEDIA = '(390px <= width <= 413px) and (resolution: 1.75dppx)'
BERLOHA_NATIVE_MEDIA = (
    '(width <= 700px) and ((width < 390px) or (width > 413px) or '
    '(resolution < 1.75dppx) or (resolution > 1.75dppx))'
)
BERLOHA_DESKTOP_ICONS = '(width > 700px)'
BERLOHA_TIMER_GLYPHS = '0123456789:'
BERLOHA_TIMER_FONT_SHA = '8888de7f3f2ee6052bdc873081663eba8d457e18291b119d687b34f62c12506c'
BERLOHA_PACKED_FONT_SHA = '51f4e2e6c185745f11d5283d14c6077acf9393be84cd316c5d7ff7020d4fb3fc'
INDEXED_MOBILE_ICON_SHA = '7a031e2dab9ceccaf19a0c0817c8ba79a9d75f3b59e3fef9e68265f0057b7bbe'
BERLOHA_JSON_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
BERLOHA_FRAME = VisibleFrame(
    marker='data-berloha-inline-cover',
    native_sizes='(max-width: 700px) calc(100vw - 48px)',
    native_avif='assets/responsive/case-cover/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-640.avif',
    native_sha='b44f79aa8e83eec5ae79e010ce9a927c014ba6eaaa7e00547fd5d694ffcb8cbd',
    native_width=640,
    fallback_url='/assets/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-1440.webp?v=d65c6e45716f',
    fallback_size=(1400, 796),
    master='assets/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-1440.webp',
    master_sha='d65c6e45716ff0c04dbb180cddb75a0d0f4f8f6a585a2d2ecb30c94a1f7fe920',
    master_size=(1400, 796),
    crop_size=(640, 364),
    crop_sha='08bec5632d1c826b0825e6d44590e839835d6e81b2c8c310974594f4c9f67828',
)
MARKOSOLI_VAULT_PAGE = Path('en/portfolio/2024/markosoli-vault-store/index.html')
MARKOSOLI_STORE_EN_PAGE = Path('en/portfolio/2024/markosoli-store/index.html')
STAVOVA_UK_PAGE = Path('portfolio/2024/stavova-apartment/index.html')
MARKOSOLI_STORE_693_AVIF = (
    'assets/responsive/case-cover/portfolio/markosoli-store/markosoli-store-02-693-q45.avif'
)
STAVOVA_EN_PAGE = Path('en/portfolio/2024/stavova-apartment/index.html')
EXACT_FAVICON = 'assets/favicon.ico'
EXACT_COVERS = {
    MARKOSOLI_VAULT_PAGE:
        'assets/responsive/case-cover/portfolio/markosoli-vault-store/markosoli-vault-store-01-768.avif',
    STAVOVA_EN_PAGE:
        'assets/responsive/case-cover/portfolio/stavova-apartment/stavova-apartment-01-768.avif',
    MARKOSOLI_STORE_EN_PAGE: MARKOSOLI_STORE_693_AVIF,
    STAVOVA_UK_PAGE:
        'assets/responsive/case-cover/portfolio/stavova-apartment/stavova-apartment-01-768.avif',
}
EXACT_MOBILE_SIZES = '(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))'
# The 693w asset covers up to 412 CSS px at 1.75 DPR.


def _compact_cover(output, image, profile):
    attrs = _attributes(image)
    reference = urlsplit(attrs['src']).path
    if reference != profile.cover:
        raise ValueError(f'Reviewed case cover source has changed: {reference}')
    if profile.native_source:
        candidates = {urlsplit(entry.strip().split()[0]).path for entry in attrs['srcset'].split(',')}
        if profile.native_source not in candidates:
            raise ValueError(f'Native cover is no longer a responsive source: {profile.native_source}')
        reference = profile.native_source

    target_width, target_height = profile.size
    with Image.open(output / reference.lstrip('/')) as original:
        width, height = original.size
        if profile.native_source and width * target_height != height * target_width:
            raise ValueError(f'Native cover aspect ratio has changed: {reference}')
        # Preserve the original 2:1 frame or the reviewed centered crop.
        margin = (width - round(height * target_width / target_height)) // 2
        if (margin < 0 or (margin == 0 and not profile.native_source) or
                height < target_height or width < target_width):
            raise ValueError(f'Cover cannot supply its existing mobile crop: {reference}')
        bounds = (margin, 0, width - margin, height)
        frame = original.convert('RGB').crop(bounds).resize(profile.size, Image.Resampling.LANCZOS)
    payload = BytesIO()
    frame.save(payload, 'AVIF', quality=profile.quality, speed=0 if profile.native_source else 1, max_threads=1)
    encoded = payload.getvalue()
    if len(encoded) > profile.max_bytes:
        raise ValueError(f'Compact cover exceeded its byte budget: {reference}')
    return encoded


def _exact_cover_media(asset_path):
    max_width = 412 if asset_path == MARKOSOLI_STORE_693_AVIF else 420
    return (f'(390px <= width <= {max_width}px) and (resolution: 1.75dppx)',
            f'(width <= 700px) and ((width < 390px) or (width > {max_width}px) or '
            '(resolution < 1.75dppx) or (resolution > 1.75dppx))')


def _exact_inline_source(output, source, asset_path):
    # Chromium selects the same existing AVIF in the reviewed profile.
    # Keep the original adaptive AVIF and WebP outside the inline media rule.
    asset = (output / asset_path).read_bytes()
    url = '/' + asset_path + '?v=' + sha256(asset).hexdigest()[:12]
    attrs = _attributes(source)
    candidates = {entry.strip() for entry in attrs['srcset'].split(',')}
    width, height = (693, 520) if asset_path == MARKOSOLI_STORE_693_AVIF else (768, 576)
    # The existing sizes require more than 655 pixels at 390 CSS px.
    # An intermediate descriptor could change the selected asset.
    if (not attrs['sizes'].startswith(EXACT_MOBILE_SIZES + ', ') or
            f'{url} {width}w' not in candidates or
            any(656 <= int(item.rsplit(maxsplit=1)[1].removesuffix('w')) < width for item in candidates)):
        raise ValueError(f'Case no longer uses its reviewed {width}w cover: {asset_path}')
    with Image.open(BytesIO(asset)) as cover:
        if cover.format != 'AVIF' or cover.size != (width, height):
            raise ValueError(f'Case cover changed its reviewed dimensions: {asset_path}')
        cover.verify()
    uri = asset_data_uri('image/avif', asset)
    media, _ = _exact_cover_media(asset_path)
    tag = (f'<source type="image/avif" media="{media}" '
           f'srcset="{uri} {width}w" sizes="{attrs["sizes"]}">')
    return tag, len(asset)


def _prepend_font_preload(html, font):
    hint = (f'<link rel="preload" as="font" type="font/woff2" crossorigin '
            f'href="{asset_data_uri("font/woff2", font)}">')
    return VIEWPORT.subn(lambda tag: tag[0] + hint, html)


def _scoped_case_roboto(output, html, controller, *, regular_extra=''):
    document = Document(html).root
    html_node, = document.find(lambda node: node.tag == 'html')
    language = html_node.attrs.get('lang')
    headings = document.find(lambda node: node.tag == 'h3')
    labels = document.find(lambda node: node.has_class('eyebrow'))
    title = consent_copy(controller, language, has_notice=False)['title']
    # These labels and headings use the existing 400 master. Keep a
    # complementary face for any other glyphs and the full 300 coverage.
    regular = set(map(ord, ' '.join([
        title, *(node.text() for node in headings), *(node.text().upper() for node in labels),
    ])))
    regular.update(map(ord, regular_extra))
    characters = critical_characters(html, controller, language, has_notice=False)
    return inline_critical_roboto(output, html, characters, regular_characters=regular)


def _optimize_exact_case(output, page, asset_path):
    relative = page.relative_to(output)
    html = page.read_text()
    _, source, image, preload, _ = _cover_tags(html)
    source_attrs, preload_attrs = _attributes(source), _attributes(preload)
    if (source_attrs.get('media') != '(max-width: 700px)' or
            preload_attrs.get('media') != source_attrs['media'] or
            preload_attrs.get('imagesrcset') != source_attrs['srcset'] or
            preload_attrs.get('imagesizes') != source_attrs['sizes']):
        raise ValueError(f'Case cover no longer matches its reviewed preload: {page}')
    inline, size = _exact_inline_source(output, source, asset_path)
    _, external_media = _exact_cover_media(asset_path)
    html = html.replace(source, _replace_attribute(source, 'media', external_media) + inline, 1)
    html = html.replace(preload, _replace_attribute(preload, 'media', external_media), 1)
    controller = (output / 'analytics-consent.js').read_text()
    if relative != STAVOVA_EN_PAGE:
        html, font, _, _ = _scoped_case_roboto(output, html, controller)
    else:
        characters = critical_characters(html, controller, 'en', has_notice=False)
        html, font, _, _ = inline_critical_roboto(output, html, characters)
    html, viewports = _prepend_font_preload(html, font)
    if viewports != 1:
        raise ValueError(f'Case needs exactly one viewport before the font preload: {page}')
    html = embed_critical_asset(html, 'link', 'href', FAVICON_PNG, 'image/png', output, 1)
    html, icons = FAVICON_ICO.subn(lambda tag: f'{tag[1]} media="{DESKTOP_ICON_MEDIA}">', html)
    if icons != 1:
        raise ValueError(f'Case is missing its original desktop icon: {page}')
    # Preserve the original brand images and keep their shared request
    # below the cover priority in the initial rendering window.
    logos = LOGO_IMAGE.findall(html)
    if len(logos) != 2 or any('fetchpriority' in _attributes(tag) for tag, _ in logos):
        raise ValueError(f'Expected two original logo images without a priority hint: {page}')
    html = LOGO_IMAGE.sub(r'\1 fetchpriority="low"\2', html)
    page.write_text(html)
    return size


def _visible_frame_inputs(output, page, html, source, image, profile, *,
                          frame_css=GEOMETRY, native_media='(max-width: 700px)'):
    avif = _attributes(source)
    webp = _attributes(image)
    viewports = VIEWPORT.findall(html)
    if (len(viewports) != 1 or
            _attributes(viewports[0]).get('content', '').replace(' ', '') != 'width=device-width,initial-scale=1'):
        raise ValueError(f'Visible frame requires its reviewed device viewport: {page}')
    expected_original = f'/{profile.native_avif}?v={profile.native_sha[:12]} {profile.native_width}w'
    expected_master = f'/{profile.master}?v={profile.master_sha[:12]} {profile.master_size[0]}w'
    fallback_width, fallback_height = map(str, profile.fallback_size)
    if (frame_css not in html or not avif.get('sizes', '').startswith(profile.native_sizes + ', ') or
            unescape(avif.get('media', '')) != native_media or
            expected_original not in avif.get('srcset', '').split(', ') or
            webp.get('sizes') != avif.get('sizes') or
            webp.get('srcset', '').split(', ')[-1] != expected_master or
            (webp.get('src'), webp.get('width'), webp.get('height'), webp.get('fetchpriority')) !=
            (profile.fallback_url, fallback_width, fallback_height, 'high')):
        raise ValueError(f'Case cover has changed its reviewed frame or native sources: {page}')
    native = (output / profile.native_avif).read_bytes()
    master = (output / profile.master).read_bytes()
    if sha256(native).hexdigest() != profile.native_sha or sha256(master).hexdigest() != profile.master_sha:
        raise ValueError(f'Original case cover or archived WebP master has changed: {page}')
    return master


def _encode_visible_frame(master, profile):
    # Keep exactly the field shown at width minus 48 px, height 72vw and
    # object-position center 58%. Only crop the axis with excess image area.
    width, height = profile.crop_size
    with Image.open(BytesIO(master)) as original:
        if (original.format != 'WEBP' or original.size != profile.master_size or original.n_frames != 1 or
                original.info.get('icc_profile')):
            raise ValueError('Source is not the reviewed WebP master')
        scale = min(Fraction(original.width, width), Fraction(original.height, height))
        crop_width, crop_height = width * scale, height * scale
        left = (original.width - crop_width) / 2
        top = (original.height - crop_height) * Fraction(58, 100)
        box = tuple(map(float, (left, top, left + crop_width, top + crop_height)))
        cropped = original.convert('RGB').resize(profile.crop_size, Image.Resampling.LANCZOS, box=box)
    encoded = BytesIO()
    cropped.save(encoded, 'AVIF', quality=profile.quality, subsampling=profile.subsampling,
                 range='full', speed=3, max_threads=1)
    payload = encoded.getvalue()
    if sha256(payload).hexdigest() != profile.crop_sha:
        raise ValueError(f'AVIF encoder did not produce the reviewed visible frame: {profile.master}')
    return payload


def _visible_frame_source(payload, profile):
    uri = asset_data_uri('image/avif', payload)
    media, _ = profile.media
    return (f'<source type="image/avif" media="{media}" srcset="{uri} {profile.crop_size[0]}w" '
            f'sizes="calc(100vw - 48px)" {profile.marker}>')


def _visible_frame_icons(output, desktop_media=DESKTOP_ICON_MEDIA, *, mobile_png=None):
    png = (output / FAVICON_PNG).read_bytes()
    ico = (output / EXACT_FAVICON).read_bytes()
    if sha256(png).hexdigest() != VISIBLE_FRAME_PNG_SHA or sha256(ico).hexdigest() != VISIBLE_FRAME_ICO_SHA:
        raise ValueError('Favicons no longer match the reviewed original PNG and ICO')
    ico_tag = f'<link rel="icon" href="/{EXACT_FAVICON}?v={VISIBLE_FRAME_ICO_SHA[:12]}" sizes="any"'
    png_tag = '<link rel="icon" type="image/png" sizes="32x32" href="'
    desktop_png = png_tag + f'/{FAVICON_PNG}?v={VISIBLE_FRAME_PNG_SHA[:12]}"'
    return (ico_tag + '>', desktop_png + '>', ico_tag + f' media="{desktop_media}">',
            desktop_png + f' media="{desktop_media}">',
            png_tag + asset_data_uri('image/png', png if mobile_png is None else mobile_png) +
            '" media="(max-width: 700px)">')


def _inline_visible_frame_dependencies(output, page, html, *,
                                       regular_extra='', desktop_media=DESKTOP_ICON_MEDIA, mobile_png=None):
    controller = (output / 'analytics-consent.js').read_text()
    html, font, _, _ = _scoped_case_roboto(output, html, controller, regular_extra=regular_extra)
    html, viewports = _prepend_font_preload(html, font)
    logos = LOGO_IMAGE.findall(html)
    original_ico, original_png, desktop_ico, desktop_png, mobile_png = _visible_frame_icons(
        output, desktop_media, mobile_png=mobile_png)
    if (viewports != 1 or len(logos) != 2 or any('fetchpriority' in _attributes(tag) for tag, _ in logos) or
            html.count(original_ico) != 1 or html.count(original_png) != 1):
        raise ValueError(f'Case is missing its original logos, icons or viewport: {page}')
    html = LOGO_IMAGE.sub(r'\1 fetchpriority="low"\2', html)
    html = html.replace(original_ico, desktop_ico, 1).replace(original_png, desktop_png + mobile_png, 1)
    return html


def _optimize_visible_frame(output, page, profile):
    html = page.read_text()
    _, source, image, preload, _ = _cover_tags(html)
    master = _visible_frame_inputs(output, page, html, source, image, profile)
    if (profile.marker in html or _attributes(preload).get('media') != '(max-width: 700px)' or
            _attributes(preload).get('imagesrcset') != _attributes(source).get('srcset') or
            _attributes(preload).get('imagesizes') != _attributes(source).get('sizes')):
        raise ValueError(f'Native cover preload is not in its reviewed state: {page}')
    same_cover = profile.crop_sha == profile.native_sha
    if same_cover:
        payload = (output / profile.native_avif).read_bytes()
        with Image.open(BytesIO(payload)) as image_file:
            if image_file.format != 'AVIF' or image_file.size != profile.crop_size or image_file.n_frames != 1:
                raise ValueError(f'Inline image differs from the reviewed native AVIF: {page}')
    else:
        payload = _encode_visible_frame(master, profile)
    if profile.decoding:
        if 'decoding' in _attributes(image):
            raise ValueError(f'Unexpected case decoding hint: {page}')
        html = html.replace(image, f'{image[:-1]} decoding="{profile.decoding}">', 1)
    html = html.replace(source, _visible_frame_source(payload, profile) + source, 1)
    _, preload_media = profile.media
    html = html.replace(preload, _replace_attribute(preload, 'media', preload_media), 1)
    mobile_png = _indexed_mobile_icon(output) if page.relative_to(output) == MARKOSOLI_VAULT_UK_PAGE else None
    html = _inline_visible_frame_dependencies(output, page, html, mobile_png=mobile_png)
    _validate_visible_frame(output, page, html, profile)
    page.write_text(html)
    return len(payload)


def _validate_visible_frame(output, page, html, profile):
    picture, source, image, preload, _ = _cover_tags(html)
    _visible_frame_inputs(output, page, html, source, image, profile)
    _, preload_media = profile.media
    compact = re.findall(r'<source\b[^>]*\b' + profile.marker + r'\b[^>]*>', picture)
    if profile.decoding and _attributes(image).get('decoding') != profile.decoding:
        raise ValueError(f'Case decoding changed: {page}')
    if (len(compact) != 1 or html.count(profile.marker) != 1 or compact[0] + source not in picture or
            unescape(_attributes(preload).get('media', '')) != preload_media or
            _attributes(preload).get('imagesrcset') != _attributes(source).get('srcset') or
            _attributes(preload).get('imagesizes') != _attributes(source).get('sizes')):
        raise ValueError(f'Compact source must precede the native fallback and match its preload guard: {page}')
    uri, _ = _attributes(compact[0]).get('srcset', '').split()
    prefix, payload = uri.split(',', 1)
    encoded = b64decode(payload, validate=True)
    if (prefix != 'data:image/avif;base64' or html.count(uri) != 1 or
            sha256(encoded).hexdigest() != profile.crop_sha or compact[0] != _visible_frame_source(encoded, profile)):
        raise ValueError(f'First frame differs from the reviewed single AVIF candidate: {page}')
    mobile_png = _indexed_mobile_icon(output) if page.relative_to(output) == MARKOSOLI_VAULT_UK_PAGE else None
    _validate_visible_frame_dependencies(output, page, html, mobile_png=mobile_png)


def _validate_visible_frame_dependencies(output, page, html, desktop_media=DESKTOP_ICON_MEDIA, *, mobile_png=None):
    _, _, desktop_ico, desktop_png, mobile_png = _visible_frame_icons(output, desktop_media, mobile_png=mobile_png)
    document = Document(html).root
    icons = document.find(lambda node: node.tag == 'link' and node.attrs.get('rel') == 'icon')
    if [icon.attrs for icon in icons] != [_attributes(tag) for tag in (desktop_ico, desktop_png, mobile_png)]:
        raise ValueError(f'Mobile and desktop icons differ from the reviewed media and original bytes: {page}')
    versioned_logo = '/' + LOGO + '?v=' + sha256((output / LOGO).read_bytes()).hexdigest()[:12]
    logos = LOGO_IMAGE.findall(html)
    if (len(logos) != 2 or any(_attributes(tag).get('fetchpriority') != 'low' for tag, _ in logos) or
            html.count(f'srcset="{versioned_logo}"') != 2):
        raise ValueError(f'Case must retain both original shared logos at low priority: {page}')
    _validate_font_preload(document, html, page)


def _reviewed_berloha_frame():
    # Retain the reviewed 640×364 full-frame encode. AV1 encoder builds can
    # change these bytes even when the archived master and settings match.
    path = Path(__file__).with_name('case_cover_assets') / 'berloha-lounge-bar-lviv-640.avif'
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != BERLOHA_FRAME.crop_sha:
        raise ValueError('Berloha build input differs from the reviewed full-frame AVIF')
    with Image.open(BytesIO(payload)) as image:
        if image.format != 'AVIF' or image.size != BERLOHA_FRAME.crop_size or image.n_frames != 1:
            raise ValueError('Berloha build input changed its reviewed AVIF geometry')
    return payload


def _berloha_frame_source(payload, sizes):
    uri = asset_data_uri('image/avif', payload)
    return (f'<source type="image/avif" media="{escape(BERLOHA_MEDIA)}" srcset="{uri} 640w" '
            f'sizes="{sizes}" {BERLOHA_FRAME.marker}>')


def _indexed_mobile_icon(output):
    path = Path(__file__).with_name('case_cover_assets') / 'berloha-mobile-favicon.png'
    replacement = path.read_bytes()
    if sha256(replacement).hexdigest() != INDEXED_MOBILE_ICON_SHA:
        raise ValueError('Indexed mobile favicon changed its reviewed PNG bytes')
    with Image.open(output / FAVICON_PNG) as original, Image.open(BytesIO(replacement)) as image:
        if (image.format != 'PNG' or image.size != original.size or
                image.convert('RGBA').tobytes() != original.convert('RGBA').tobytes()):
            raise ValueError('Indexed mobile favicon changed its original pixels')
    return replacement


def _repack_berloha_font(font):
    if sha256(font).hexdigest() != BERLOHA_TIMER_FONT_SHA:
        raise ValueError('Berloha timer font changed its reviewed WOFF2 input')
    # The pinned input has no optional WOFF2 blocks and two zero pad bytes.
    # Recompress the same transformed tables and update the two lengths.
    block_end = len(font) - 2
    block_start = block_end - unpack_from('>I', font, 20)[0]
    transformed = brotli.decompress(font[block_start:block_end])
    compressed = brotli.compress(transformed, mode=brotli.MODE_FONT, quality=10, lgwin=16)
    padding = (-block_start - len(compressed)) % 4
    header = bytearray(font[:block_start])
    pack_into('>I', header, 8, block_start + len(compressed) + padding)
    pack_into('>I', header, 20, len(compressed))
    packed = bytes(header) + compressed + b'\0' * padding
    if sha256(packed).hexdigest() != BERLOHA_PACKED_FONT_SHA:
        raise ValueError('Berloha timer font did not reproduce its lossless WOFF2')
    return packed


def _optimize_berloha_transport(output, html):
    font_uri, = set(FONT_URI.findall(html))
    if html.count(font_uri) != 3:
        raise ValueError('Berloha requires one shared font for the preload and both weights')
    font = b64decode(font_uri.split(',', 1)[1], validate=True)
    html = html.replace(font_uri, asset_data_uri('font/woff2', _repack_berloha_font(font)))
    *_, original_icon = _visible_frame_icons(output, BERLOHA_DESKTOP_ICONS)
    *_, indexed_icon = _visible_frame_icons(output, BERLOHA_DESKTOP_ICONS, mobile_png=_indexed_mobile_icon(output))
    if html.count(original_icon) != 1:
        raise ValueError('Berloha requires the reviewed inline mobile icon')
    html = html.replace(original_icon, indexed_icon, 1)
    schema, = BERLOHA_JSON_LD.finditer(html)
    if schema.end() > html.index('</head>') or html.count('</body>') != 1:
        raise ValueError('Berloha requires one existing structured data script in the head')
    html = html[:schema.start()] + html[schema.end():]
    return html.replace('</body>', schema[0] + '</body>', 1)


def _optimize_berloha_cover(output, page):
    html = page.read_text()
    _, source, image, preload, _ = _cover_tags(html)
    _visible_frame_inputs(output, page, html, source, image, BERLOHA_FRAME, frame_css=BERLOHA_GEOMETRY)
    if BERLOHA_FRAME.marker in html or _attributes(preload).get('media') != '(max-width: 700px)':
        raise ValueError('Berloha preload no longer matches the reviewed native cover')
    payload = _reviewed_berloha_frame()
    compact = _berloha_frame_source(payload, _attributes(source)['sizes'])
    native = _replace_attribute(source, 'media', BERLOHA_NATIVE_MEDIA)
    html = html.replace(source, native + compact, 1)
    html = html.replace(preload, _replace_attribute(preload, 'media', BERLOHA_NATIVE_MEDIA), 1)
    # Chromium can paint its native video's time label in weight 400 while
    # laying out the first frame. Keep the original digits and colon inline.
    html = _inline_visible_frame_dependencies(output, page, html, regular_extra=BERLOHA_TIMER_GLYPHS,
                                              desktop_media=BERLOHA_DESKTOP_ICONS)
    html = _optimize_berloha_transport(output, html)
    _validate_berloha_cover(output, page, html)
    page.write_text(html)
    return len(payload)


def _validate_berloha_cover(output, page, html):
    picture, source, image, preload, _ = _cover_tags(html)
    profile = BERLOHA_FRAME
    _visible_frame_inputs(output, page, html, source, image, profile, frame_css=BERLOHA_GEOMETRY,
                          native_media=BERLOHA_NATIVE_MEDIA)
    compact = re.findall(r'<source\b[^>]*\b' + profile.marker + r'\b[^>]*>', picture)
    if (len(compact) != 1 or html.count(profile.marker) != 1 or source + compact[0] not in picture or
            unescape(_attributes(preload).get('media', '')) != BERLOHA_NATIVE_MEDIA):
        raise ValueError('Berloha cover does not match its reviewed native preload and frame')
    uri, _ = _attributes(compact[0]).get('srcset', '').split()
    prefix, payload = uri.split(',', 1)
    encoded = b64decode(payload, validate=True)
    if (prefix != 'data:image/avif;base64' or html.count(uri) != 1 or
            sha256(encoded).hexdigest() != profile.crop_sha or
            compact[0] != _berloha_frame_source(encoded, _attributes(source)['sizes'])):
        raise ValueError('Berloha inline AVIF differs from the reviewed original frame')
    _validate_visible_frame_dependencies(output, page, html, BERLOHA_DESKTOP_ICONS,
                                         mobile_png=_indexed_mobile_icon(output))
    font_uri, = set(FONT_URI.findall(html))
    if (html.count(font_uri) != 3 or
            sha256(b64decode(font_uri.split(',', 1)[1], validate=True)).hexdigest() != BERLOHA_PACKED_FONT_SHA):
        raise ValueError('Berloha requires the reviewed shared WOFF2')
    schema, = BERLOHA_JSON_LD.finditer(html)
    if html[schema.end():schema.end() + 7] != '</body>':
        raise ValueError('Berloha requires the original structured data before the body closes')


def optimize_case_cover_first_paint(output):
    output = generated_root(output)
    sizes = {str(route.parent): _optimize_case(output, output / route, profile)
             for route, profile in CASES.items()}
    sizes.update({str(route.parent): _optimize_exact_case(output, output / route, asset)
                  for route, asset in EXACT_COVERS.items()})
    sizes.update({str(route.parent): _optimize_visible_frame(output, output / route, profile)
                  for route, profile in VISIBLE_FRAMES.items()})
    sizes[str(BERLOHA_PAGE.parent)] = _optimize_berloha_cover(output, output / BERLOHA_PAGE)
    return sizes


def _optimize_case(output, page, profile):
    html = page.read_text()
    _, source, image, preload, _ = _cover_tags(html)
    if (profile.frame_css not in html or
            _attributes(source).get('media') != '(max-width: 700px)' or
            _attributes(preload).get('media') != '(max-width: 700px)'):
        raise ValueError(f'Cover no longer matches its reviewed frame or breakpoint: {page}')

    encoded = _compact_cover(output, image, profile)
    uri = asset_data_uri('image/avif', encoded)
    compact = (f'<source type="image/avif" media="{profile.cover_media}" '
               f'srcset="{uri} {profile.size[0]}w" sizes="{profile.sizes}" {profile.marker}>')
    # The original candidates stay first for their media range so the standard
    # responsive preload and fallback checks continue to use the same pair.
    html = html.replace(source, _replace_attribute(source, 'media', profile.original_media) + compact, 1)
    html = html.replace(preload, _replace_attribute(preload, 'media', profile.original_media), 1)
    html = html.replace(image, f'{image[:-1]} decoding="{profile.image_decoding}">', 1)
    controller = (output / 'analytics-consent.js').read_text()
    html, font, _, _ = _scoped_case_roboto(output, html, controller)
    # Keep logo requests below the cover priority. Reviewed cases can embed the shared
    # WebP in the header so it appears without a second network round trip.
    html, logos = LOGO_IMAGE.subn(r'\1 fetchpriority="low"\2', html)
    if profile.inline_header_logo:
        header, end_header, content = html.partition('</header>')
        header = embed_critical_asset(header, 'source', 'srcset', LOGO, 'image/webp', output, 1)
        header, header_logos = LOGO_IMAGE.subn(
            lambda tag: f'{tag[1]} decoding="{profile.image_decoding}"{tag[2]}', header)
        content, footer_logos = LOGO_IMAGE.subn(r'\1 loading="lazy"\2', content)
        if not end_header or header_logos != 1 or footer_logos != 1:
            raise ValueError(f'Expected one header logo and one footer logo: {page}')
        html = header + end_header + content
    html = embed_critical_asset(html, 'link', 'href', FAVICON_PNG, 'image/png', output, 1)
    html, icons = FAVICON_ICO.subn(lambda tag: f'{tag[1]} media="{DESKTOP_ICON_MEDIA}">', html)
    # Use the exact URL shared by both scoped Roboto faces. This starts font
    # loading before layout can fall back to another font and lay out again.
    html, viewports = _prepend_font_preload(html, font)
    if logos != 2 or icons != 1 or viewports != 1:
        raise ValueError(f'Case is missing its logos, desktop icon or viewport: {page}')
    page.write_text(html)
    return len(encoded)


def validate_case_cover_first_paint(output, page, html):
    relative = page.relative_to(output)
    frame = VISIBLE_FRAMES.get(relative)
    if any(profile.marker in html and profile != frame for profile in VISIBLE_FRAMES.values()):
        raise ValueError(f'Compact cover was applied outside its reviewed case: {page}')
    if BERLOHA_FRAME.marker in html and relative != BERLOHA_PAGE:
        raise ValueError(f'Berloha compact cover was applied outside its reviewed case: {page}')
    if frame is not None:
        _validate_visible_frame(output, page, html, frame)
        return
    if relative == BERLOHA_PAGE:
        _validate_berloha_cover(output, page, html)
        return
    if relative in EXACT_COVERS:
        picture, source, image, preload, _ = _cover_tags(html)
        asset = EXACT_COVERS[relative]
        inline, _ = _exact_inline_source(output, source, asset)
        _, external_media = _exact_cover_media(asset)
        if (picture.count(inline) != 1 or
                any(unescape(_attributes(tag).get('media', '')) != external_media
                    for tag in (source, preload)) or
                _attributes(image).get('fetchpriority') != 'high'):
            raise ValueError(f'Case cover or responsive fallback differs from its reviewed profile: {page}')
        metadata = Document(html).root
        icons = metadata.find(lambda node: node.tag == 'link' and node.attrs.get('rel') == 'icon')
        ico_asset = (output / EXACT_FAVICON).read_bytes()
        png = asset_data_uri('image/png', (output / FAVICON_PNG).read_bytes())
        desktop_ico = '/' + EXACT_FAVICON + '?v=' + sha256(ico_asset).hexdigest()[:12]
        valid_icons = (any(icon.attrs.get('href') == png and icon.attrs.get('sizes') == '32x32'
                           for icon in icons) and
                       any(icon.attrs.get('href') == desktop_ico and
                           icon.attrs.get('media') == DESKTOP_ICON_MEDIA for icon in icons))
        logo_asset = (output / LOGO).read_bytes()
        logo_tags = LOGO_IMAGE.findall(html)
        logo = '/' + LOGO + '?v=' + sha256(logo_asset).hexdigest()[:12]
        if any(_attributes(tag).get('fetchpriority') != 'low' for tag, _ in logo_tags):
            raise ValueError(f'Case must use the original shared logo at low priority: {page}')
        if not valid_icons or html.count(f'srcset="{logo}"') != 2 or len(logo_tags) != 2:
            raise ValueError(f'Case must keep the original favicon, shared logos and image fallbacks: {page}')
        _validate_font_preload(metadata, html, page)
        return
    profile = CASES.get(relative)
    markers = [case.marker for case in CASES.values() if case.marker in html]
    if profile is None:
        if markers:
            raise ValueError(f'Compact cover was applied outside the reviewed cases: {page}')
        return
    if markers != [profile.marker]:
        raise ValueError(f'Unexpected compact cover marker: {page}')

    picture, source, image, preload, _ = _cover_tags(html)
    compact, = re.findall(r'<source[^>]*\b' + profile.marker + r'\b[^>]*>', picture)
    attrs = _attributes(compact)
    if (attrs.get('media') != profile.cover_media or attrs.get('sizes') != profile.sizes or
            attrs.get('type') != 'image/avif' or
            any(unescape(_attributes(tag).get('media', '')) != profile.original_media for tag in (source, preload)) or
            _attributes(image).get('decoding') != profile.image_decoding or profile.frame_css not in html):
        raise ValueError(f'Case responsive cover or preload changed: {page}')
    uri, width = attrs['srcset'].split()
    mime, data = uri.split(',', 1)
    encoded = b64decode(data, validate=True)
    if mime != 'data:image/avif;base64' or width != f'{profile.size[0]}w' or len(encoded) > profile.max_bytes:
        raise ValueError(f'Inline cover has an unexpected descriptor or payload: {page}')
    with Image.open(BytesIO(encoded)) as cover:
        if cover.format != 'AVIF' or cover.size != profile.size:
            raise ValueError(f'Inline cover has unexpected dimensions: {page}')
        cover.verify()
    logos = LOGO_IMAGE.findall(html)
    logo_sources = re.findall(r'<source\b[^>]*\bsrcset="/' + re.escape(LOGO) + r'\?v=[a-f0-9]+"', html)
    if len(logos) != 2 or any(
            _attributes(image).get('fetchpriority') != 'low' for image, _ in logos):
        raise ValueError(f'Case must use the original shared logo at low priority: {page}')
    if profile.inline_header_logo:
        header, _, content = html.partition('</header>')
        logo = asset_data_uri('image/webp', (output / LOGO).read_bytes())
        if (header.count(f'srcset="{logo}"') != 1 or len(logo_sources) != 1 or
                logo_sources[0] not in content or
                _attributes(logos[0][0]).get('decoding') != profile.image_decoding or
                _attributes(logos[1][0]).get('loading') != 'lazy'):
            raise ValueError(f'Expected the exact inline header logo and lazy footer logo: {page}')
    elif len(logo_sources) != 2:
        raise ValueError(f'Case must retain both versioned logo sources: {page}')
    metadata = Document(html).root
    icons = metadata.find(lambda node: node.tag == 'link' and node.attrs.get('rel') == 'icon')
    inline_png = asset_data_uri('image/png', (output / FAVICON_PNG).read_bytes())
    if (not any(icon.attrs.get('href') == inline_png and icon.attrs.get('sizes') == '32x32' for icon in icons) or
            not any(urlsplit(icon.attrs.get('href', '')).path == '/assets/favicon.ico' and
                    icon.attrs.get('media') == DESKTOP_ICON_MEDIA for icon in icons)):
        raise ValueError(f'Case is missing its original mobile or desktop icon: {page}')
    _validate_font_preload(metadata, html, page)


def _validate_font_preload(metadata, html, page):
    fonts = metadata.find(lambda node: node.tag == 'link' and
                          node.attrs.get('rel') == 'preload' and node.attrs.get('as') == 'font')
    faces = FONT_URI.findall(''.join(re.findall(r'<style\b[^>]*>(.*?)</style>', html, re.S)))
    if (len(fonts) != 1 or len(faces) != 2 or set(faces) != {fonts[0].attrs.get('href')} or
            'crossorigin' not in fonts[0].attrs or VIEWPORT.search(html).end() > html.index(faces[0])):
        raise ValueError(f'Font preload does not match both inline Roboto faces: {page}')
