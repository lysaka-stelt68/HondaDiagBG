"""Honda CAN 29-bit адреси и DID правила за разпознаване на модулите.

Генериран от tools/gen_data.py по данни на huhwhatbruh/HondaDiagnosticSuite (GPL-3.0).
Всяко правило: система | условие. Условия: comms_ok, did:XXXX=ok|noreply, l_8 <оп> N.
"""

CAN_RULES: dict[int, list[tuple[str, str, str]]] = {
    0x01: [
        ('AIMA2BAT', 'comms_ok & did:2003=noreply & did:2002=noreply & did:2004=noreply & did:2005=noreply & did:2000=noreply & did:2801=ok & l_8 == 4', ''),
        ('EVBAT', 'comms_ok & did:2003=ok', ''),
        ('FC-BAT', 'comms_ok & did:2003=noreply & did:2002=noreply & did:2004=noreply & did:2005=noreply & did:2000=noreply & did:2801=ok & l_8 != 4', ''),
        ('HEV2BAT', 'comms_ok & did:2003=noreply & did:2002=noreply & did:2004=ok', ''),
        ('HEVBAT', 'comms_ok & did:2003=noreply & did:2002=ok', ''),
        ('IMABAT', 'comms_ok & did:2003=noreply & did:2002=noreply & did:2004=noreply & did:2005=noreply & did:2000=ok', ''),
        ('NSXBAT', 'comms_ok & did:2003=noreply & did:2002=noreply & did:2004=noreply & did:2005=ok', ''),
    ],
    0x02: [
        ('AIMA2MOT', 'comms_ok & did:2104=noreply & did:2102=noreply & did:2107=noreply & did:2100=noreply & did:2109=noreply & did:2801=ok & l_8 == 4', ''),
        ('EVMOT', 'comms_ok & did:2104=ok', ''),
        ('FC-MOT', 'comms_ok & did:2104=noreply & did:2102=noreply & did:2107=noreply & did:2100=noreply & did:2109=noreply & did:2801=ok & l_8 != 4', ''),
        ('HEV2MOT-TRC', 'comms_ok & did:2104=noreply & did:2102=noreply & did:2107=ok', ''),
        ('HEVMOT_TRC', 'comms_ok & did:2104=noreply & did:2102=ok', ''),
        ('IMAMOT', 'comms_ok & did:2104=noreply & did:2102=noreply & did:2107=noreply & did:2100=ok', ''),
        ('NSXMOT', 'comms_ok & did:2104=noreply & did:2102=noreply & did:2107=noreply & did:2100=noreply & did:2109=ok', ''),
    ],
    0x03: [
        ('IMABAT', 'always', ''),
    ],
    0x04: [
        ('IMAMOT', 'always', ''),
    ],
    0x05: [
        ('AIMA', 'comms_ok & did:2000=ok', ''),
    ],
    0x06: [
        ('FC-VCU', 'comms_ok & did:2103=noreply & did:2108=noreply & did:2801=ok', ''),
        ('HEV2MOT-GEN', 'comms_ok & did:2103=noreply & did:2108=ok', ''),
        ('HEVMOT_GEN', 'comms_ok & did:2103=ok', ''),
    ],
    0x07: [
        ('FC-MG', 'comms_ok & did:2800=noreply & did:2801=ok', ''),
        ('MGECU', 'comms_ok & did:2800=ok', ''),
    ],
    0x08: [
        ('NSXTMU-L', 'comms_ok & did:2105=noreply & did:210A=ok', ''),
        ('TMU-L', 'comms_ok & did:2105=ok', ''),
    ],
    0x09: [
        ('NSXTMU-R', 'comms_ok & did:2106=noreply & did:210B=ok', ''),
        ('TMU-R', 'comms_ok & did:2106=ok', ''),
    ],
    0x0B: [
        ('SBW', 'comms_ok & did:30A0=ok', ''),
    ],
    0x0E: [
        ('CVT', 'comms_ok & did:2200=noreply & did:2300=ok', ''),
        ('EAT', 'comms_ok & did:2200=ok', 'CANEAT'),
        ('EVPS', 'comms_ok & did:3000=ok', ''),
        ('PGM-FI', 'comms_ok & did:2600=ok', ''),
    ],
    0x10: [
        ('DIESEL', 'comms_ok & did:2600=noreply & did:2500=ok', ''),
        ('EVPS', 'comms_ok & did:3000=ok', ''),
        ('PGM-FI', 'comms_ok & did:2600=ok', ''),
    ],
    0x11: [
        ('ACM', 'comms_ok & did:3010=ok', ''),
        ('EVPS', 'comms_ok & did:3000=ok', ''),
        ('PGM-FI', 'comms_ok & did:2600=ok', ''),
    ],
    0x15: [
        ('FC-CHG', 'comms_ok & did:2801=ok', ''),
    ],
    0x1C: [
        ('DCT', 'comms_ok & did:3020=ok', ''),
    ],
    0x1D: [
        ('CVT', 'comms_ok & did:2200=noreply & did:2300=ok', ''),
        ('EAT', 'comms_ok & did:2200=ok', 'CANEAT'),
    ],
    0x1E: [
        ('CVT', 'comms_ok & did:2400=noreply & did:3080=noreply & did:2200=noreply & did:2300=ok', ''),
        ('EAT', 'comms_ok & did:2400=noreply & did:3080=noreply & did:2200=ok', 'CANEAT'),
        ('EAT', 'comms_ok & did:2400=noreply & did:3080=ok', 'CAN9AT'),
        ('i-SHIFT', 'comms_ok & did:2400=ok', ''),
    ],
    0x25: [
        ('E-DPS', 'comms_ok & did:6110=ok', ''),
        ('SH-AWD', 'comms_ok & did:6110=noreply & did:6119=ok', ''),
    ],
    0x26: [
        ('TPMS', 'comms_ok & did:6000=ok', ''),
    ],
    0x27: [
        ('ACM', 'comms_ok & did:3010=ok', ''),
    ],
    0x28: [
        ('HONDA ABS', 'comms_ok & did:4000=ok', ''),
    ],
    0x29: [
        ('EPB', 'comms_ok & did:4100=ok', ''),
    ],
    0x2A: [
        ('ESB', 'comms_ok & did:4200=ok', ''),
    ],
    0x2B: [
        ('EVPS', 'comms_ok & did:4350=ok', 'CANEVPS2'),
    ],
    0x30: [
        ('EPS', 'comms_ok & did:4800=ok', ''),
    ],
    0x38: [
        ('RTC', 'comms_ok & did:5000=ok', ''),
    ],
    0x3A: [
        ('ARC', 'comms_ok & did:5200=ok', ''),
    ],
    0x53: [
        ('SRS', 'comms_ok & did:8000=ok', ''),
    ],
    0x5B: [
        ('EPT_L', 'comms_ok & did:8200=ok', ''),
    ],
    0x5C: [
        ('EPT_R', 'comms_ok & did:8280=ok', ''),
    ],
    0x5E: [
        ('FC-H2shut', 'comms_ok & did:8100=ok', ''),
    ],
    0x60: [
        ('METER', 'comms_ok & did:7000=ok', ''),
    ],
    0x61: [
        ('HUD', 'comms_ok & did:7100=ok', ''),
    ],
    0xB0: [
        ('IDAS', 'comms_ok & did:A800=ok & l_8 > 31', ''),
        ('IHCC', 'comms_ok & did:A800=ok & l_8 <= 31', ''),
    ],
    0xB1: [
        ('FCM', 'comms_ok & did:A900=ok', ''),
    ],
    0xB4: [
        ('CTBA', 'comms_ok & did:AC00=ok', ''),
    ],
    0xB6: [
        ('MVCS', 'comms_ok & did:B100=ok', ''),
    ],
    0xB7: [
        ('PSR', 'comms_ok & did:AB00=ok', ''),
    ],
    0xD1: [
        ('FCMOT', 'comms_ok & did:3200=ok', ''),
    ],
    0xD2: [
        ('FC', 'comms_ok & did:3100=noreply & did:2801=ok', ''),
        ('FC-ISU', 'comms_ok & did:3100=ok', ''),
    ],
    0xD8: [
        ('AVAS', 'comms_ok & did:C100=ok', ''),
    ],
    0xD9: [
        ('BBC', 'comms_ok & did:C140=ok', ''),
    ],
    0xE0: [
        ('ISC', 'comms_ok & did:C200=ok', ''),
    ],
    0xEE: [
        ('CANGWB', 'comms_ok & did:C010=ok', ''),
    ],
    0xEF: [
        ('CANGW', 'comms_ok & did:C000=ok', ''),
    ],
}

# Всички адреси, които HDS проверява (вкл. тези само с comms_failed правила).
ALL_KNOWN_ADDRESSES: list[int] = [0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0B, 0x0E, 0x10, 0x11, 0x15, 0x1C, 0x1D, 0x1E, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x30, 0x38, 0x3A, 0x53, 0x5B, 0x5C, 0x5E, 0x60, 0x61, 0xB0, 0xB1, 0xB4, 0xB6, 0xB7, 0xD1, 0xD2, 0xD8, 0xD9, 0xE0, 0xEE, 0xEF]
