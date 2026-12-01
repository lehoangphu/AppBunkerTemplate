# App icon audit — October 2026

All 21 registered apps and the launcher now have complete browser/install icon families.
Previously, the shared shell emitted one generic favicon after app-specific head tags;
most PWA icons were monograms. Second Brain and Battleship lacked shared generated assets.

| App | Current mark | Action |
| --- | --- | --- |
| Pickleball Strategy | Court and tactical route | New |
| K-Resume | Resume and career arrow | New |
| Vy Email System | Verified envelope | New |
| StockSim | Market chart | New |
| Second Brain | Connected knowledge nodes | New |
| TranslatorDemo | Two speech bubbles | New |
| Vietnamese Translator | Speech bubble and Vietnamese star | New |
| Personal Assistant | Mint and gold compass | Preserved |
| Book Reader | Open book and listening bars | New |
| LegalRally | Existing gauge | Preserved |
| MeetingApp | Calendar and conversation | New |
| MasterBuilder | Building blocks and creation spark | New |
| Anle | Media gallery | New |
| Fate Reader | Celestial chart | New |
| Meditation Timers | Owner-selected meditation artwork | Preserved |
| Memorial | Candle | New |
| Prank Sound | Owner-selected photo | Preserved |
| Battleship | Naval ship and waves | New |
| Pickleball racket | Paddle and tournament bracket | New |
| Music Note Learning | Musical notes | New |
| Reading grade 2 | Book and comprehension check | New |
| AppBunker launcher | App grid | New |

See the [icon standard](platform-ui.md#distinctive-app-icons) for source ownership, exact formats,
regeneration, replacement and validation. Legacy shared paths remain available; current app
head/manifest/launcher references use app-owned content-versioned assets. Physical installation
and OS home-screen cache refresh are separate from served asset verification.
