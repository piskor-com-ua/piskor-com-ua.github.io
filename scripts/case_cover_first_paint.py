"""Inline a compact cover and first-paint assets on individually reviewed cases."""
from base64 import b64decode
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
from html import unescape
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


SHINGLE_COVER = CaseCover(
    '/assets/portfolio/shingle-house-pidriasne/house-garden-day-1440.webp',
    'data-shingle-inline-cover',
    quality=32,
    max_bytes=8_600,
    inline_header_logo=True,
    image_decoding='async',
    size=(640, 320),
    # The original 640w candidate covers (413 - 48) CSS px at 1.75 DPR.
    mobile_width=413,
    sizes='calc(100vw - 48px)',
    frame_css='.project-cover img{object-position:center;aspect-ratio:2/1;height:auto}',
    native_source='/assets/portfolio/shingle-house-pidriasne/house-garden-day-2200.webp',
)

CASES = {
    Path('portfolio/2022/shingle-house-pidriasne/index.html'): replace(
        SHINGLE_COVER, marker='data-shingle-uk-inline-cover', inline_header_logo=False),
    Path('en/portfolio/2022/shingle-house-pidriasne/index.html'): SHINGLE_COVER,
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
    frame_css: str = GEOMETRY
    timer: bool = False

    @property
    def media(self):
        if self.min_width is None:
            return _visible_frame_media(self.max_width)
        return (f'({self.min_width}px <= width <= {self.max_width}px) and (resolution <= 1.75dppx)',
                f'(width <= 700px) and ((width < {self.min_width}px) or (width > {self.max_width}px) or (resolution > 1.75dppx))')


INDEXED_ICON_PAGES = {
    Path('portfolio/2020/bortnianskoho-apartment/index.html'),
    Path('portfolio/2020/dolce-flower-lviv/index.html'),
    Path('portfolio/2020/family-house-solonka/index.html'),
    Path('portfolio/2020/green-accent-loft-apartment/index.html'),
    Path('portfolio/2020/sholts-restaurant-drohobych/index.html'),
    Path('portfolio/2021/two-level-loft-lviv/index.html'),
    Path('portfolio/2024/markosoli-vault-store/index.html'),
}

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
def _project_frame(slug, image, *, native_sha, fallback_version, master_sha, crop_sha,
                        quality, master_size=(2200, 1650), fallback_height=1080,
                        ratio='96vw, 973.33333px', native_width=768):
    base = f'portfolio/{slug}/{image}'
    return VisibleFrame(
        marker=f'data-{slug}-inline-cover',
        native_sizes=f'(max-width: 700px) max(calc(100vw - 48px), min({ratio}))',
        native_avif=f'assets/responsive/case-cover/{base}-{native_width}.avif',
        native_sha=native_sha, native_width=native_width,
        fallback_url=f'/assets/{base}-1440.webp?v={fallback_version}',
        fallback_size=(1440, fallback_height),
        master=f'assets/{base}-2200.webp', master_sha=master_sha, master_size=master_size,
        crop_size=(656, 530), crop_sha=crop_sha, quality=quality, subsampling='4:2:0',
        min_width=320, max_width=420, decoding='async',
    )


CHILDCARE_FRAME = _project_frame(
    'childcare-centre-lviv', 'childcare-centre-lviv-01',
    native_sha='0549062c1b0201b902adb97e232a7b124f7fa1d43050c2775b6e6aa8f90baaca',
    fallback_version='b378cde7aef7',
    master_sha='1c807141fe4b5456274617bdbcf686adfd9d86ac1983b14226c3b347f3f092f4',
    crop_sha='1a48667f72f0f049ccf613e244c86f602366b9ad7eecaea7be93bfeb1b081758',
    master_size=(2188, 1641),
    quality=32,
)
ZABAVA_UK_FRAME = _project_frame(
    'zabava-restaurant-sambir', 'zabava-restaurant-sambir-01',
    native_sha='310eaa49f9fec00e2df5dc3e1a634255866dfc53b35bd1ad57f4fed5e3d32bc8',
    fallback_version='25f39667bafd',
    master_sha='cfc8aa1a8430f2569a688045dd317a939f958c062f1c0496f236753700105c19',
    crop_sha='ada7e6dbdcc925431330e5c641d5233889c53788cc0fb74b494d575004112068',
    quality=24,
)

FRAMES_2020 = {
    'bartativ-house-reconstruction': VisibleFrame(
        marker='data-bartativ-house-reconstruction-inline-cover',
        native_sizes='(max-width: 700px) calc(100vw - 48px)',
        native_avif='assets/responsive/case-cover/portfolio/bartativ-house-reconstruction/entrance-facade-768.avif',
        native_sha='db4b4a502bb891de42a2667c270663169f9b5e862b88a101b3575a43450cf85c',
        native_width=768,
        fallback_url='/assets/portfolio/bartativ-house-reconstruction/entrance-facade-1440.webp?v=b3952d60fd4b',
        fallback_size=(1440, 810),
        master='assets/portfolio/bartativ-house-reconstruction/entrance-facade-2200.webp',
        master_sha='c8ee481ef0e411c0cc619aef1fe00d9b02ca6597855257342d88ec91dc01c718',
        master_size=(1920, 1080),
        crop_size=(656, 369),
        crop_sha='0f16120a08261395d9b17d69bcf047103acfcf55958eb703590daa8db2757f52',
        quality=34,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
        frame_css='.bartativ-house-reconstruction-page .project-cover img{aspect-ratio:16/9;height:auto;object-position:center}',
    ),
    'bortnianskoho-apartment': VisibleFrame(
        marker='data-bortnianskoho-apartment-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(126.47428vw, 1282.3087px))',
        native_avif='assets/responsive/case-cover/portfolio/bortnianskoho-apartment/dining-02-768.avif',
        native_sha='40b06d7e6646171074917cfe76d3fbcf0e1cc863f3934c45bc9f369d682adcd0',
        native_width=768,
        fallback_url='/assets/portfolio/bortnianskoho-apartment/dining-02-1440.webp?v=66c2e38460f2',
        fallback_size=(1400, 797),
        master='assets/portfolio/bortnianskoho-apartment/dining-02-1440.webp',
        master_sha='66c2e38460f21550549963a6ac210b7fbb386e0c2f74f22e43b1d18f65b87a98',
        master_size=(1400, 797),
        crop_size=(656, 530),
        crop_sha='e6fc562b01e4accdab5f49a1f873cfd61e6e95e30b6ef958eab8aa4fe972a0c6',
        quality=28,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'dolce-flower-lviv': VisibleFrame(
        marker='data-dolce-flower-lviv-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(96vw, 973.33333px))',
        native_avif='assets/responsive/case-cover/portfolio/dolce-flower-lviv/dolce-flower-01-768.avif',
        native_sha='606d7f1a09193c91e178f5dce4a607c7f9549906c54091d29722ea20f595158a',
        native_width=768,
        fallback_url='/assets/portfolio/dolce-flower-lviv/dolce-flower-01-1440.webp?v=51fa14937892',
        fallback_size=(1280, 960),
        master='assets/portfolio/dolce-flower-lviv/dolce-flower-01-1440.webp',
        master_sha='51fa149378920887a8bb1e7f7a3df7c89787de3a44a3a4f99a1eceda9715f408',
        master_size=(1280, 960),
        crop_size=(656, 530),
        crop_sha='15398c61c73d6b9179df78da511a4a4e716f3d0f0c48457d9119eaef4664d34e',
        quality=24,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'family-house-solonka': VisibleFrame(
        marker='data-family-house-solonka-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(126.73267vw, 1284.9285px))',
        native_avif='assets/responsive/case-cover/portfolio/family-house-solonka/solonka-living-01-768.avif',
        native_sha='bcc22e4642db1b67cf02cedf46524d4054dd73c79ab0f3d5dbe00ea13032abc3',
        native_width=768,
        fallback_url='/assets/portfolio/family-house-solonka/solonka-living-01-1440.webp?v=f57dc8725d50',
        fallback_size=(1440, 819),
        master='assets/portfolio/family-house-solonka/solonka-living-01-2200.webp',
        master_sha='083ea466fc5ec3cd1b856db8653dbcb8c82fa0599195588b982e52f320a91388',
        master_size=(1600, 909),
        crop_size=(656, 530),
        crop_sha='858f7f0441abbb9d340ea93d8ec9975682b7ff10c63dd8c54e829bc48dfb768c',
        quality=26,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'green-accent-loft-apartment': VisibleFrame(
        marker='data-green-accent-loft-apartment-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(126.76056vw, 1285.2113px))',
        native_avif='assets/responsive/case-cover/portfolio/green-accent-loft-apartment/living-01-768.avif',
        native_sha='f640a68c6cc669e411928129a7df765a2e227a1594fc0989c590eddca93b43b2',
        native_width=768,
        fallback_url='/assets/portfolio/green-accent-loft-apartment/living-01-1440.webp?v=36f25dbe2d69',
        fallback_size=(1440, 818),
        master='assets/portfolio/green-accent-loft-apartment/living-01-2200.webp',
        master_sha='eaf8a6532b9db5b524d206b67f19cbc3b1376cd73fd4832ffa694783b809d7ca',
        master_size=(1500, 852),
        crop_size=(656, 530),
        crop_sha='a4fa5e4a725bf537dee0c50fe7040830ff308ef057207f3d7098889dd0554411',
        quality=32,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'meduza-lounge-lviv': VisibleFrame(
        marker='data-meduza-lounge-lviv-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(127.1vw, 1288.6528px))',
        native_avif='assets/responsive/case-cover/portfolio/meduza-lounge-lviv/portals-01-768.avif',
        native_sha='c154543e920819d81af4ec14b1a04bd762cbe9ee479c6de70a48b18e62ea031e',
        native_width=768,
        fallback_url='/assets/portfolio/meduza-lounge-lviv/portals-01-1440.webp?v=fd021f4ae135',
        fallback_size=(1271, 720),
        master='assets/portfolio/meduza-lounge-lviv/portals-01-1440.webp',
        master_sha='fd021f4ae1359d4e16091bf7191405d49da1f0e7a0a7f474ef4b6a8641d29313',
        master_size=(1271, 720),
        crop_size=(656, 530),
        crop_sha='a9b7ba6e2d526c2f4cd47118ef0c280eed1c64c78ca88f35755244f15832f966',
        quality=28,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'shenc-park-yavoriv': VisibleFrame(
        marker='data-shenc-park-yavoriv-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(79.182482vw, 802.82238px))',
        native_avif='assets/responsive/case-cover/portfolio/shenc-park-yavoriv/restaurant-02-768.avif',
        native_sha='b9cd45d2b2e431be8bbb3bc51970880be65fcbb2d1e6c4c92e7cbd0fd93be68a',
        native_width=768,
        fallback_url='/assets/portfolio/shenc-park-yavoriv/restaurant-02-1440.webp?v=11f1aba53f7d',
        fallback_size=(1440, 1310),
        master='assets/portfolio/shenc-park-yavoriv/restaurant-02-2200.webp',
        master_sha='de85ac13d58ac1349786fb26117dd4b010c0cba44434dd31323a477843bf6a38',
        master_size=(1808, 1644),
        crop_size=(656, 596),
        crop_sha='eb0884168c67cca0ce001b9415dfa7b113f819b55d27633e859f9f7233c4fe4b',
        quality=30,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'sholts-restaurant-drohobych': VisibleFrame(
        marker='data-sholts-restaurant-drohobych-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(110.85044vw, 1123.9003px))',
        native_avif='assets/responsive/case-cover/portfolio/sholts-restaurant-drohobych/vaults-01-768.avif',
        native_sha='c8e6671ab322e0805ce6567f1dfc5387a2413548d92f09dca4f51911b64eff9e',
        native_width=768,
        fallback_url='/assets/portfolio/sholts-restaurant-drohobych/vaults-01-1440.webp?v=9377e70fada5',
        fallback_size=(1440, 936),
        master='assets/portfolio/sholts-restaurant-drohobych/vaults-01-2200.webp',
        master_sha='d01068a5b2636d9c00819f8ec00c711dd311ef86540ce2f1c1a3135e294777af',
        master_size=(2100, 1364),
        crop_size=(656, 530),
        crop_sha='137e06bc5f3a3d56fea4742f96f4208b87b2457de39e46c6df7bc5b0d7730121',
        quality=26,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'urban-loft-odesa': VisibleFrame(
        marker='data-urban-loft-odesa-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(60.60795vw, 614.49727px))',
        native_avif='assets/responsive/case-cover/portfolio/urban-loft-odesa/odesa-kitchen-dining-02-768.avif',
        native_sha='fb532b2c42ed5d7681961f08fff834fd08b12fac1d9ad2e6db7daa78793e5596',
        native_width=768,
        fallback_url='/assets/portfolio/urban-loft-odesa/odesa-kitchen-dining-02-1440.webp?v=71adb0481617',
        fallback_size=(1080, 1283),
        master='assets/portfolio/urban-loft-odesa/odesa-kitchen-dining-02-1440.webp',
        master_sha='71adb048161779522fe68cb354d9d39740284ae3601d2d16a5fecdb3f6c983e1',
        master_size=(1080, 1283),
        crop_size=(656, 779),
        crop_sha='871c8ce1b028f0b0ecc64c1a277ee6cae9a98a134d5aec79d8fcf2021f367d81',
        quality=28,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
    'zhyvyi-khlib-bakery-lviv': VisibleFrame(
        marker='data-zhyvyi-khlib-bakery-lviv-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(69.707263vw, 706.75419px))',
        native_avif='assets/responsive/case-cover/portfolio/zhyvyi-khlib-bakery-lviv/bakery-counter-768.avif',
        native_sha='4350c76ea5a4a33502224a7f274f72f67be856256a6d9ddc88834f55c1d8c3ca',
        native_width=768,
        fallback_url='/assets/portfolio/zhyvyi-khlib-bakery-lviv/bakery-counter-1440.webp?v=880cd05b5b52',
        fallback_size=(1440, 1488),
        master='assets/portfolio/zhyvyi-khlib-bakery-lviv/bakery-counter-2200.webp',
        master_sha='b764536d0781f35b7b10b1d17d9e3ab37be03f17ebe0ac91a3d2ce73aadecf1d',
        master_size=(1733, 1790),
        crop_size=(656, 678),
        crop_sha='122ab4707194e4335d278da82f24f75067ed52d96fffb2013c649cfd23f6f7ce',
        quality=26,
        subsampling='4:2:0',
        max_width=420,
        min_width=320,
        decoding='async',
    ),
}

FRAMES_2021 = {
    'aurum-blue-apartment-lviv': VisibleFrame(
        marker='data-aurum-blue-apartment-lviv-inline-cover',
        native_sizes='(max-width: 700px) calc(100vw - 48px)',
        native_avif='assets/responsive/case-cover/portfolio/aurum-blue-apartment-lviv/kitchen-overview-768.avif',
        native_sha='b096a6a140a7e5f9228caa36c1eb3f0716faa5818ce89579a1e164411f608312', native_width=768,
        fallback_url='/assets/portfolio/aurum-blue-apartment-lviv/kitchen-overview-1440.webp?v=41e0c2be9def',
        fallback_size=(1440, 1080),
        master='assets/portfolio/aurum-blue-apartment-lviv/kitchen-overview-2200.webp',
        master_sha='81cf0c0e2bc5c637fbde349b5d0ef5b75ec1567c9130fa4aca1e41e68cff5bd3',
        master_size=(1500, 1125), crop_size=(657, 438),
        crop_sha='9041c19dbe73f3bf140ab77b6568c9a06beacd497f491419303bbe31674a8f30',
        quality=28, subsampling='4:2:0', min_width=320, max_width=420, decoding='async',
        frame_css='.aurum-blue-apartment-lviv-page .project-cover img{aspect-ratio:3/2;height:auto;object-position:center}',
    ),
    'berloha-lounge-bar-lviv': VisibleFrame(
        marker='data-berloha-lounge-bar-lviv-inline-cover',
        native_sizes='(max-width: 700px) calc(100vw - 48px)',
        native_avif='assets/responsive/case-cover/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-640.avif',
        native_sha='b44f79aa8e83eec5ae79e010ce9a927c014ba6eaaa7e00547fd5d694ffcb8cbd', native_width=640,
        fallback_url='/assets/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-1440.webp?v=d65c6e45716f',
        fallback_size=(1400, 796),
        master='assets/portfolio/berloha-lounge-bar-lviv/lounge-bar-overview-1440.webp',
        master_sha='d65c6e45716ff0c04dbb180cddb75a0d0f4f8f6a585a2d2ecb30c94a1f7fe920',
        master_size=(1400, 796), crop_size=(653, 371),
        crop_sha='680a01b56b31d996efac1cf18cd3fd02f42427a375e09ba2cd3473cc41766206',
        quality=34, subsampling='4:2:0', min_width=320, max_width=420, decoding='async',
        frame_css='.berloha-lounge-bar-lviv-page .project-cover img{aspect-ratio:1400/796;height:auto;object-position:center}',
        timer=True,
    ),
    'davydiv-house': _project_frame(
        'davydiv-house', 'davydiv-house-01',
        native_sha='d7ef86fc6d0c2c83a5624cce08d80434f541fbe7ccd0a8494ea878928be11b6c',
        fallback_version='fa3c1b17a82e',
        master_sha='b4bdf65e6419afd2d11d53332d794a6f650d8e0143aa2d4c6e12f6bb74b10ede',
        crop_sha='c4123a3801fe280a5f88c475a780b202e7aa80be8636f337bfd38216a91470b7',
        master_size=(2200, 1650), fallback_height=1080, native_width=768,
        ratio='96vw, 973.33333px', quality=42,
    ),
    'light-classic-apartment-briukhovychi': _project_frame(
        'light-classic-apartment-briukhovychi', 'living-01',
        native_sha='bee19483eae2bcbff03c9af942d599abb7433509891b54abcbd33f1219b64c81',
        fallback_version='a21e7aa92b78',
        master_sha='bcd321e085f70ecad8bf93125afc6080b6b214eb2d0452018e83436b0264fd7e',
        crop_sha='2ee329e080980772dd7c365e5516a1b4db4a8159aae793dfca6a1955acaf6ad1',
        master_size=(1600, 1222), fallback_height=1100, native_width=768,
        ratio='94.271686vw, 955.81015px', quality=23,
    ),
    'marko-luxe-restaurant-lviv': _project_frame(
        'marko-luxe-restaurant-lviv', 'hall-012',
        native_sha='1a26d118671d6f79407f0e6851889f52553db8a6013edb809655747ef8beb382',
        fallback_version='fd9b532f7c01',
        master_sha='033bf2efdd0feb51f9f00503e2a658f0008232f183d3c6d7bac901e734b36ce4',
        crop_sha='62a1357534632526c7ac8b42703f23f601b29652a6faac0b6fc54909deb4c20f',
        master_size=(2042, 1205), fallback_height=850, native_width=960,
        ratio='122.01162vw, 1237.0622px', quality=22,
    ),
    'pine-house-soluky': _project_frame(
        'pine-house-soluky', 'arrival-facade',
        native_sha='21662e3f763cd8855a15f259f95596d0ac124831f89b7f43766721c89824adc6',
        fallback_version='2cc4040352d0',
        master_sha='7f59a3bf529aee6d6d6eba6429c3ddb4fad5ee893ea5aba3c8cdb927d0aad2ac',
        crop_sha='caba460ebb454b2f7a66a44c9ab0efd4613cfcb1275b6a073e62f8c4dbf5c4c7',
        master_size=(1536, 1024), fallback_height=960, native_width=960,
        ratio='108vw, 1095px', quality=24,
    ),
    'turquoise-home-briukhovychi': _project_frame(
        'turquoise-home-briukhovychi', 'living-01',
        native_sha='82e778fab830798c094ad47818145f64b62b2bb3baf0f50ed9ec7764990d2145',
        fallback_version='5ae06d8d760f',
        master_sha='9bc3649f82b0cfc27df8329d637d7e9d3ce9142b7218363193dbc769b6d5459e',
        crop_sha='4fb3a8539cef4df30a9476e62466bca94b89db51fc91cb1d5dadeb146c9b913d',
        master_size=(1900, 1080), fallback_height=819, native_width=960,
        ratio='126.66667vw, 1284.2593px', quality=26,
    ),
    'two-level-loft-lviv': VisibleFrame(
        marker='data-two-level-loft-lviv-inline-cover',
        native_sizes='(max-width: 700px) calc(110.07598vw - 52.836472px)',
        native_avif='assets/responsive/case-cover/portfolio/bedroom-lighting-automation/dining-table-768.avif',
        native_sha='6a324fb2f548dbf44e549fcba86a35879c7297f4edd3703e69216afb8b9017a9', native_width=768,
        fallback_url='/assets/portfolio/bedroom-lighting-automation/dining-table-1440.webp?v=2255f66d5f88',
        fallback_size=(1440, 873),
        master='assets/portfolio/bedroom-lighting-automation/dining-table-2200.webp',
        master_sha='785ff40a94d43ed30fe1b39e8dd34ee43abb8988e67e1dc957675837cec20edb',
        master_size=(1666, 1009), crop_size=(657, 438),
        crop_sha='c5226dbd948b20600137136cda4f87cfc0067bcb1bfdb0913bc3e17629916e23',
        quality=17, subsampling='4:2:0', min_width=320, max_width=420, decoding='async',
        frame_css='.bedroom-lighting-automation-page .project-cover img{aspect-ratio:3/2;height:auto;object-position:center}',
        timer=True,
    ),
    'vasha-terasa-showroom': VisibleFrame(
        marker='data-vasha-terasa-showroom-inline-cover',
        native_sizes='(max-width: 700px) max(calc(100vw - 48px), min(127.98vw, 1297.575px))',
        native_avif='assets/responsive/case-cover/catalog/portfolio/vasha-terasa-showroom/vasha-terasa-hall-01-960.avif',
        native_sha='629db12ff640fdedc5b971bc14bff9dc77657b8f921eb5567675c1e97aac5a87', native_width=960,
        fallback_url='/assets/portfolio/vasha-terasa-showroom/vasha-terasa-hall-01-1440.webp?v=3e934ca942d4',
        fallback_size=(1422, 800),
        master='assets/portfolio/vasha-terasa-showroom/vasha-terasa-hall-01-1440.webp',
        master_sha='3e934ca942d407a92eb08cfb52817d4a8cb80de6404ba96d34dd7e58aeb47a62',
        master_size=(1422, 800), crop_size=(656, 530),
        crop_sha='b03cd06263ef24665824779f6878b01551e5d02a3bb55adfbb05cc897ef4e2c8',
        quality=30, subsampling='4:2:0', min_width=320, max_width=420, decoding='async',
    ),
}


FRAMES_2023 = {
    'apartment-shevchenka-lviv': _project_frame(
        'apartment-shevchenka-lviv', 'apartment-shevchenka-lviv-01',
        native_sha='1a4d64b81e5ac302ffc38c243d88b2266f1c26de64cace0280059df4873b9a36',
        fallback_version='cb2fb0a3bdbe',
        master_sha='1fccac1c5acd9521b2940255a4065bfc0084562099ee9645926a088125132fec',
        crop_sha='f95b94ee0346439d9a66c7e751c7c6174f34f842d80ef88bdda845e810934046',
        quality=36,
    ),
    'avalon-flex-apartment': _project_frame(
        'avalon-flex-apartment', 'avalon-flex-apartment-01',
        native_sha='dacffee46d6d4cd62fa17f4ef52247f349d8d6ff41fa309331810525ae0fc205',
        fallback_version='b549ad83050a',
        master_sha='4cf7589b16d590267d60fb35b7ba697398c478eb3329d874a737ac9eb1a0ec2c',
        crop_sha='1287831b39ae1d6ea341ad5040429c42db8817e61aba827d86aaf9333a924176',
        quality=38,
    ),
    'avalon-holiday-apartment': _project_frame(
        'avalon-holiday-apartment', 'avalon-holiday-apartment-01',
        native_sha='f38eebe18229fb9eaeee7987eedc2c6bf82824714ee03c3c36fd0090f6efc2ab',
        fallback_version='946ff93382a3',
        master_sha='5f36cc3cba32465ed389de46e9cf54687a075010b07037ed59b8029244433205',
        crop_sha='f54bf5cf22f1ed3b19bd2f08a6547827108f5c4dbb867280d8f6cfa9d887c209',
        quality=32,
    ),
    'coffee-power-lviv': _project_frame(
        'coffee-power-lviv', 'coffee-power-lviv-01',
        native_sha='d8b9d5134ee950b322e2867448dba8a75f204972675771f1cf6c057d93c0b3f3',
        fallback_version='a6efacb9c16b',
        master_sha='a3020025bbb05551b8ea6254d295d05e5ff9b7f5f7ea883fe5605a0c3ac3b49b',
        crop_sha='6960745bc09e0820d4ee4e68e057e576cc5be2e061e7b4aa7002ee746edbb2c5',
        quality=36,
    ),
    'private-house-briukhovychi': _project_frame(
        'nevelychuka', 'nevelychuka-01',
        native_sha='660f68cf6ffba607b3bd01008ccf20210c37e53b0e74c63abd7087efb0c45f57',
        fallback_version='9eb0701771b3',
        master_sha='46a612aba4d2bcf98fc05eaba58ff4f2c6f52a41c85458165380e537dce2d75b',
        crop_sha='50bf0a8fc473cec33960dca0e777410ad44b721705ecbceb8f648a3c66b6f630',
        master_size=(1839, 1028), fallback_height=805, native_width=960,
        ratio='128.80156vw, 1305.9047px',
        quality=38,
    ),
    'troyanda-zhytomyr': _project_frame(
        'troyanda-zhytomyr', 'troyanda-zhytomyr-01',
        native_sha='cee4e9e25680db6726a1a2edd9bb2e181321d91ee3f94c88d4ef6bdce4ee7809',
        fallback_version='699a51aaf072',
        master_sha='cba705b4c6e393e9b41c27a18902e92181954b1993fc7bd1fe0941491d734fe9',
        crop_sha='6ffa75a59b4148a647c981f62146cdcf4e4f449b7e4e5f3fb3b77c47754b84dc',
        quality=26,
    ),
    'troyanda': _project_frame(
        'troyanda', 'troyanda-01',
        native_sha='5df74a164d5fe42065be6175b78ce2279d5b2c7e9136c5b801c231075593ce0a',
        fallback_version='f310274bbe12',
        master_sha='7d67ae8a4fd791dbc32fd47cf58a9626ee62d444b076f442e01fd3f143810e24',
        crop_sha='d512fa6314336f845a4a8a7e5b886815b974c6aac7533decdd703d91e6caa8ae',
        quality=34,
    ),
    'two-storey-house-briukhovychi': _project_frame(
        'two-storey-house-briukhovychi', 'two-storey-house-briukhovychi-01',
        native_sha='b14e94c2bfc900cc44c5a2ec8a55109eb2341522186d5d4eb33dbe2bcfa557ee',
        fallback_version='a07651caeb74',
        master_sha='f7576dbb6af4517f88437c38ebfd5afafa934a6bd1d4b38b0dd7d001ec3c9628',
        crop_sha='a72671faec1f531ab7d2d487675b88769219c28f069c64fd358a5db107d6f7c2',
        quality=38,
    ),
    'zamartynivska-40-apartment': _project_frame(
        'zamartynivska-40-apartment', 'zamartynivska-40-apartment-02',
        native_sha='52210a7b3992dc84513f42b1df0647fa05ec775fc34f1388847a9c4ecc9149b3',
        fallback_version='2d0c4244444f',
        master_sha='66389d25f11b8f5bfa26d8d31728a006dff6d6f593cb11220ff9fe9c0ab59b0a',
        crop_sha='0d3fc757cb921a3a3d763fd218db53cb886ee9c850b6a5a6d633e6d79718ca09',
        quality=36,
    ),
}


FRAMES_2024 = (
    _project_frame(
        'domazhyr-house', 'domazhyr-house-01',
        native_sha='fb861b7cfe5bee8eb3a688dce299224d2877316f19f51adb4a8da671be1354de',
        fallback_version='4de24c2e7189',
        master_sha='474c84acdc06208b4edf2fe11fc980fb53b2fa2d0b0b6b23a08874430200c7d3',
        crop_sha='a4987cae212bc3ac4eb644db0f7867b2070431fbf0f4d83e751fad1a15502b8b',
        quality=34,
    ),
    _project_frame(
        'fitme-fitness-club', 'fitme-fitness-club-03',
        native_sha='04b6ee823e7b9dae65e3fe0787bd3797cd8e9b387077f1fc75a315065b100677',
        fallback_version='0b1a6ff9bede',
        master_sha='6552bd09c66a74642b30183b828bf714cde07e032c00fdf9aee71e9a3af4db6c',
        crop_sha='493f7f342fcb0a15e6c0fe3cbe3ae7986bd40ae50c2976e993c6ea9f439b7788',
        quality=38,
    ),
    _project_frame(
        'markosoli-store', 'markosoli-store-02',
        native_sha='af4b7a2ec529f4589b6840dc8c726a8cc1f2a137a5cdf86b285c4247234b4257',
        fallback_version='5a488a80677e',
        master_sha='6701c846aeb34434416d42146f12a260c2936780f0e1ab580253d17f9445eebf',
        crop_sha='9174f8fbc8b0ee1b9504da7a30f07f08bbbb5c48c4b9b7f64a3e86c0e18a761d',
        quality=40,
    ),
    _project_frame(
        'markosoli-vault-store', 'markosoli-vault-store-01',
        native_sha='55c3263e4964a6c14240de92ae93e86782af1852b70348ff97c42cc45fc62a18',
        fallback_version='c7f8336fc8da',
        master_sha='d0ddfedd0d3cd36acec96454e720ba885cb0818ab65b6441741ecaf9c3281c8a',
        crop_sha='ec331a3320d4bf6efd79b7e1850f9441b3887d3f7ebb854262a9168f00a3a3b8',
        quality=46,
    ),
    _project_frame(
        'rosa-store', 'rosa-store-01',
        native_sha='d5d63cf874b78c97d8c6e79f09fadf6ee9a05ad5e6596e82dbe04f3d74efab24',
        fallback_version='211e07cb0dfd',
        master_sha='b9f0242f86244fb31e667a578ada12fe6c0797d05246505885e82b7ebbe9714d',
        crop_sha='95aede658ea2496ffe4196995f297d73efe875df1beeca232d2da5964d695741',
        quality=34,
    ),
    _project_frame(
        'stavova-apartment', 'stavova-apartment-01',
        native_sha='b65770933f1e4012498f6830fb3d49848b9636b955ecc264c8a71bfc1835a9a1',
        fallback_version='76cd3126a514',
        master_sha='82b723f0b66818c9367d8e0735784b6c3248468d9ab9978d9d8c95f7a27b5114',
        crop_sha='0ab9c01101173a7995b2582610ab40fd0ccc0d1f9fa38c13711a0a0eb09fa7b1',
        quality=48,
    ),
)


FRAMES_2025 = (
    _project_frame(
        'continental-apartment', 'continental-apartment-01',
        native_sha='b96566b6d017a0028905ade2f2fba474fbb874eac3f3edb13623960ce374616e',
        fallback_version='a47d9bef1f68',
        master_sha='ea20912fb350a45a7178ef664025f82fc67000eb73adc1b5c4cfc23c625cf038',
        crop_sha='04855ffcfe26c5bf6a31f3d61a2dec9fe5ab33570605e37072e6c50497c07014',
        quality=48,
    ),
    _project_frame(
        'franka-apartment', 'franka-apartment-01',
        native_sha='329ee62385ff8ba2beab4e682ac382e9160f71c1f03da624b191c1ef8a4e6a64',
        fallback_version='6e85bb6798ac',
        master_sha='b899e1c6d29e1ec34c1cce7d83b5315955841a2611fc923817548ce6a48fa180',
        crop_sha='92ecb880fd08cac46040e7a6d7c35102c7c282b6aa13f3f8c3a2b808ada49e86',
        quality=48,
    ),
    _project_frame(
        'gogolya-apartment', 'gogolya-apartment-01',
        native_sha='a759251571370edcd70b2a54015014d915d31becd5a263e2e4c58bbb2136b001',
        fallback_version='93e9d070f779',
        master_sha='078ad5ac5418b3b204be3ed69be27cadadb980fadab64e356cf440159d4d299c',
        crop_sha='577a1564467371ebe31f35b437d3e8f36d70b5556810f8ff0608edf2d69ad45e',
        quality=38,
    ),
    _project_frame(
        'lviv-apartment', 'bedroom',
        native_sha='e7897a3a7436b6f36f52cbd8755cf389ed366a241d6eab9384a413e27a5e6cb0',
        fallback_version='e4e07dbc950d',
        master_sha='58eeb4520889787119979d96f083ed335b1ba7dbb01df0943f7d9738ed8f0580',
        crop_sha='78e5959f973e6fb1d1aae708c180c153829b9b978862bdc36c2b27a06da685f2',
        quality=36, master_size=(2200, 1556), fallback_height=1018, ratio='101.79949vw, 1032.1337px',
    ),
    _project_frame(
        'neoclassic-apartment', 'neoclassic-apartment-01',
        native_sha='16e484ac3211764d2a5ef0a26255f3745cd9cf2ed9b165aa64551d4885516e31',
        fallback_version='12c38601b159',
        master_sha='a060392c42e49b87cf50d5b26e3974af7cc8a33595825ad2a0428a71a835b1e5',
        crop_sha='298c97b371d4d958213a7ae8021cc70ebb5e98a141c572ec1b8dcbc6d6de0015',
        quality=40, master_size=(2000, 1500),
    ),
    _project_frame(
        'vesteros-house', 'vesteros-house-03',
        native_sha='6626f7e2aa0b65d8843c67564b44e17f17ced154415aadf0d748f3b1c4335626',
        fallback_version='b10a337c3427',
        master_sha='8887a1e102b370a513228983ebf5e36608d8786234d1ff95d6b5bcbc5879e13f',
        crop_sha='3fa83b63bda9392c8a42cdcf73784d8f9d1090806cb786258e821f5a55b9be05',
        quality=34,
    ),
    _project_frame(
        'zamartynivska-apartment', 'zamartynivska-apartment-01',
        native_sha='ecfca25b6e204ce1ca219ed85977df0a98cdf79641f2c1acdf7dfe217e7c526f',
        fallback_version='cfc6a8c94a26',
        master_sha='183b536fbecb4f9029a44ba837f468cd3a339c6ebcc671946862fa4020aa5f71',
        crop_sha='894151499d8dafead56abf198bf301ecb1c3478abca1f873ff6cdc26d11d377f',
        quality=46,
    ),
)
# Cyrillic subsets leave less room for the cover in the first mobile response.
# Keep the English encodings and both languages' original crop geometry.
FRAMES_2020_UK = {
    'bortnianskoho-apartment': replace(
        FRAMES_2020['bortnianskoho-apartment'], marker='data-bortnianskoho-apartment-uk-inline-cover',
        quality=22,
        crop_sha='d5753a5fc81d552862ecafa40b7777a510e479d66ce52596b8da4133d7d488ef',
    ),
    'dolce-flower-lviv': replace(
        FRAMES_2020['dolce-flower-lviv'], marker='data-dolce-flower-lviv-uk-inline-cover',
        quality=18,
        crop_sha='78c664da0978c1241457c26d625c034d3f560f7dea1b49a0ed956018d35b438b',
    ),
    'green-accent-loft-apartment': replace(
        FRAMES_2020['green-accent-loft-apartment'], marker='data-green-accent-loft-apartment-uk-inline-cover',
        quality=28,
        crop_sha='12bdcad17f3e13f1740dddbabe9ae3cc5c78ed329e95f39909da50c43befbb62',
    ),
    'sholts-restaurant-drohobych': replace(
        FRAMES_2020['sholts-restaurant-drohobych'], marker='data-sholts-restaurant-drohobych-uk-inline-cover',
        quality=22,
        crop_sha='73f4b844c4b1440306018c865c0753cba6407d8c882ade84a1b9a981b8532da8',
    ),
}

VISIBLE_FRAMES = {
    **{Path(prefix, 'portfolio', '2020', slug, 'index.html'): frame
       for slug, frame in FRAMES_2020.items() for prefix in ('', 'en')
       if prefix or slug != 'shenc-park-yavoriv'},
    **{Path('portfolio', '2020', slug, 'index.html'): frame for slug, frame in FRAMES_2020_UK.items()},
    **{Path(prefix, 'portfolio', '2021', slug, 'index.html'): frame
       for slug, frame in FRAMES_2021.items() for prefix in ('', 'en')},
    Path('portfolio/2022/childcare-centre-lviv/index.html'): CHILDCARE_FRAME,
    Path('en/portfolio/2022/childcare-centre-lviv/index.html'): CHILDCARE_FRAME,
    Path('portfolio/2022/zabava-restaurant-sambir/index.html'): ZABAVA_UK_FRAME,
    # The public Briukhovychi slug differs from its original media directory.
    **{Path(prefix, 'portfolio', '2023', slug, 'index.html'): frame
       for slug, frame in FRAMES_2023.items() for prefix in ('', 'en')},
    **{Path(prefix, 'portfolio', year, Path(frame.master).parent.name, 'index.html'): frame
       for year, frames in (('2024', FRAMES_2024), ('2025', FRAMES_2025))
       for frame in frames for prefix in ('', 'en')},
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
}
BERLOHA_PAGE = Path('en/portfolio/2021/berloha-lounge-bar-lviv/index.html')
VIDEO_TIMER_GLYPHS = '0123456789:'
BERLOHA_TIMER_FONT_SHA = '8888de7f3f2ee6052bdc873081663eba8d457e18291b119d687b34f62c12506c'
BERLOHA_PACKED_FONT_SHA = '51f4e2e6c185745f11d5283d14c6077acf9393be84cd316c5d7ff7020d4fb3fc'
INDEXED_MOBILE_ICON_SHA = '7a031e2dab9ceccaf19a0c0817c8ba79a9d75f3b59e3fef9e68265f0057b7bbe'
BERLOHA_JSON_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
EXACT_FAVICON = 'assets/favicon.ico'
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


def _visible_frame_inputs(output, page, html, source, image, profile):
    avif = _attributes(source)
    webp = _attributes(image)
    viewports = VIEWPORT.findall(html)
    if (len(viewports) != 1 or
            _attributes(viewports[0]).get('content', '').replace(' ', '') != 'width=device-width,initial-scale=1'):
        raise ValueError(f'Visible frame requires its reviewed device viewport: {page}')
    expected_original = f'/{profile.native_avif}?v={profile.native_sha[:12]} {profile.native_width}w'
    expected_master = f'/{profile.master}?v={profile.master_sha[:12]} {profile.master_size[0]}w'
    fallback_width, fallback_height = map(str, profile.fallback_size)
    if (profile.frame_css not in html or not avif.get('sizes', '').startswith(profile.native_sizes + ', ') or
            unescape(avif.get('media', '')) != '(max-width: 700px)' or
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
    # The standard 72vw box uses center 58%. Fixed-ratio covers use center.
    # Crop only the axis with excess image area.
    width, height = profile.crop_size
    with Image.open(BytesIO(master)) as original:
        if (original.format != 'WEBP' or original.size != profile.master_size or original.n_frames != 1 or
                original.info.get('icc_profile')):
            raise ValueError('Source is not the reviewed WebP master')
        scale = min(Fraction(original.width, width), Fraction(original.height, height))
        crop_width, crop_height = width * scale, height * scale
        left = (original.width - crop_width) / 2
        focus = Fraction(58, 100) if profile.frame_css == GEOMETRY else Fraction(1, 2)
        top = (original.height - crop_height) * focus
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
    mobile_png = _indexed_mobile_icon(output) if page.relative_to(output) in INDEXED_ICON_PAGES else None
    # Native video controls can display a time label in Roboto 400 on first paint.
    timer = VIDEO_TIMER_GLYPHS if profile.timer else ''
    html = _inline_visible_frame_dependencies(output, page, html, mobile_png=mobile_png, regular_extra=timer)
    if page.relative_to(output) == BERLOHA_PAGE:
        html = _optimize_berloha_transport(output, html)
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
    mobile_png = _indexed_mobile_icon(output) if page.relative_to(output) in INDEXED_ICON_PAGES else None
    if page.relative_to(output) == BERLOHA_PAGE:
        _validate_berloha_transport(output, page, html)
    else:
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
    *_, original_icon = _visible_frame_icons(output, DESKTOP_ICON_MEDIA)
    *_, indexed_icon = _visible_frame_icons(output, DESKTOP_ICON_MEDIA, mobile_png=_indexed_mobile_icon(output))
    if html.count(original_icon) != 1:
        raise ValueError('Berloha requires the reviewed inline mobile icon')
    html = html.replace(original_icon, indexed_icon, 1)
    schema, = BERLOHA_JSON_LD.finditer(html)
    if schema.end() > html.index('</head>') or html.count('</body>') != 1:
        raise ValueError('Berloha requires one existing structured data script in the head')
    html = html[:schema.start()] + html[schema.end():]
    return html.replace('</body>', schema[0] + '</body>', 1)


def _validate_berloha_transport(output, page, html):
    _validate_visible_frame_dependencies(output, page, html, DESKTOP_ICON_MEDIA,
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
    sizes.update({str(route.parent): _optimize_visible_frame(output, output / route, profile)
                  for route, profile in VISIBLE_FRAMES.items()})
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
    if frame is not None:
        _validate_visible_frame(output, page, html, frame)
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


def defer_contact_masks(html):
    """Skip only the two decorative SVG masks while mobile contacts are off screen."""
    if 'messenger-mark' in html or html.count('</head>') != 1:
        raise ValueError('Expected an unmodified contact block')
    for name in ('whatsapp', 'viber'):
        icon = f'<span class="messenger-icon messenger-icon--{name}" aria-hidden="true"></span>'
        if html.count(icon) != 1:
            raise ValueError(f'Expected a single decorative {name} mask')
        html = html.replace(icon, f'<span class="messenger-mark" aria-hidden="true">{icon}</span>')
    style = ('<style>.messenger-mark{display:contents}@media screen and (max-width:700px){'
             '.messenger-mark{display:block;flex:0 0 24px;width:24px;height:24px;content-visibility:auto}}</style>')
    return html.replace('</head>', style + '</head>', 1)
