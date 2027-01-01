"""Every currency in circulation (ISO 4217, active codes), for the workspace currency, money columns and rates.

Each entry is (code, symbol, name, minor units). Left out on purpose: fund and accounting units (BOV, CLF, COU, MXV,
USN, UYI, UYW, CHE, CHW, XDR, XSU, XUA, XBA to XBD), precious metals (XAU, XAG, XPD, XPT), the test codes (XTS, XXX)
and codes that are no longer issued (BGN, CUC, HRK, SLL, ANG, ZWL, VEF, MRO, STD). Their successors are here: SLE,
XCG, ZWG, VES and VED, MRU, STN.

Symbols are the ones people read in that country (several currencies share "$", "kr" or "£"); the code stays the
exact name. Minor units say how many decimals an amount carries (JPY 0, KWD 3).
"""

from __future__ import annotations

# fmt: off
CURRENCY_TABLE: tuple[tuple[str, str, str, int], ...] = (
    ("AED", "د.إ", "UAE Dirham", 2),
    ("AFN", "؋", "Afghan Afghani", 2),
    ("ALL", "L", "Albanian Lek", 2),
    ("AMD", "֏", "Armenian Dram", 2),
    ("AOA", "Kz", "Angolan Kwanza", 2),
    ("ARS", "AR$", "Argentine Peso", 2),
    ("AUD", "A$", "Australian Dollar", 2),
    ("AWG", "ƒ", "Aruban Florin", 2),
    ("AZN", "₼", "Azerbaijani Manat", 2),
    ("BAM", "KM", "Bosnia-Herzegovina Convertible Mark", 2),
    ("BBD", "Bds$", "Barbadian Dollar", 2),
    ("BDT", "৳", "Bangladeshi Taka", 2),
    ("BHD", ".د.ب", "Bahraini Dinar", 3),
    ("BIF", "FBu", "Burundian Franc", 0),
    ("BMD", "BD$", "Bermudian Dollar", 2),
    ("BND", "B$", "Brunei Dollar", 2),
    ("BOB", "Bs.", "Bolivian Boliviano", 2),
    ("BRL", "R$", "Brazilian Real", 2),
    ("BSD", "B$", "Bahamian Dollar", 2),
    ("BTN", "Nu.", "Bhutanese Ngultrum", 2),
    ("BWP", "P", "Botswana Pula", 2),
    ("BYN", "Br", "Belarusian Ruble", 2),
    ("BZD", "BZ$", "Belize Dollar", 2),
    ("CAD", "C$", "Canadian Dollar", 2),
    ("CDF", "FC", "Congolese Franc", 2),
    ("CHF", "CHF", "Swiss Franc", 2),
    ("CLP", "CL$", "Chilean Peso", 0),
    ("CNY", "¥", "Chinese Yuan", 2),
    ("COP", "CO$", "Colombian Peso", 2),
    ("CRC", "₡", "Costa Rican Colon", 2),
    ("CUP", "₱", "Cuban Peso", 2),
    ("CVE", "Esc", "Cape Verdean Escudo", 2),
    ("CZK", "Kč", "Czech Koruna", 2),
    ("DJF", "Fdj", "Djiboutian Franc", 0),
    ("DKK", "kr", "Danish Krone", 2),
    ("DOP", "RD$", "Dominican Peso", 2),
    ("DZD", "دج", "Algerian Dinar", 2),
    ("EGP", "E£", "Egyptian Pound", 2),
    ("ERN", "Nfk", "Eritrean Nakfa", 2),
    ("ETB", "Br", "Ethiopian Birr", 2),
    ("EUR", "€", "Euro", 2),
    ("FJD", "FJ$", "Fijian Dollar", 2),
    ("FKP", "£", "Falkland Islands Pound", 2),
    ("GBP", "£", "British Pound", 2),
    ("GEL", "₾", "Georgian Lari", 2),
    ("GHS", "GH₵", "Ghanaian Cedi", 2),
    ("GIP", "£", "Gibraltar Pound", 2),
    ("GMD", "D", "Gambian Dalasi", 2),
    ("GNF", "FG", "Guinean Franc", 0),
    ("GTQ", "Q", "Guatemalan Quetzal", 2),
    ("GYD", "GY$", "Guyanese Dollar", 2),
    ("HKD", "HK$", "Hong Kong Dollar", 2),
    ("HNL", "L", "Honduran Lempira", 2),
    ("HTG", "G", "Haitian Gourde", 2),
    ("HUF", "Ft", "Hungarian Forint", 2),
    ("IDR", "Rp", "Indonesian Rupiah", 2),
    ("ILS", "₪", "Israeli New Shekel", 2),
    ("INR", "₹", "Indian Rupee", 2),
    ("IQD", "ع.د", "Iraqi Dinar", 3),
    ("IRR", "﷼", "Iranian Rial", 2),
    ("ISK", "kr", "Icelandic Krona", 0),
    ("JMD", "J$", "Jamaican Dollar", 2),
    ("JOD", "JD", "Jordanian Dinar", 3),
    ("JPY", "¥", "Japanese Yen", 0),
    ("KES", "KSh", "Kenyan Shilling", 2),
    ("KGS", "сом", "Kyrgyzstani Som", 2),
    ("KHR", "៛", "Cambodian Riel", 2),
    ("KMF", "CF", "Comorian Franc", 0),
    ("KPW", "₩", "North Korean Won", 2),
    ("KRW", "₩", "South Korean Won", 0),
    ("KWD", "د.ك", "Kuwaiti Dinar", 3),
    ("KYD", "CI$", "Cayman Islands Dollar", 2),
    ("KZT", "₸", "Kazakhstani Tenge", 2),
    ("LAK", "₭", "Lao Kip", 2),
    ("LBP", "ل.ل", "Lebanese Pound", 2),
    ("LKR", "Rs", "Sri Lankan Rupee", 2),
    ("LRD", "L$", "Liberian Dollar", 2),
    ("LSL", "L", "Lesotho Loti", 2),
    ("LYD", "ل.د", "Libyan Dinar", 3),
    ("MAD", "د.م.", "Moroccan Dirham", 2),
    ("MDL", "L", "Moldovan Leu", 2),
    ("MGA", "Ar", "Malagasy Ariary", 2),
    ("MKD", "ден", "Macedonian Denar", 2),
    ("MMK", "K", "Myanmar Kyat", 2),
    ("MNT", "₮", "Mongolian Tugrik", 2),
    ("MOP", "MOP$", "Macanese Pataca", 2),
    ("MRU", "UM", "Mauritanian Ouguiya", 2),
    ("MUR", "₨", "Mauritian Rupee", 2),
    ("MVR", "Rf", "Maldivian Rufiyaa", 2),
    ("MWK", "MK", "Malawian Kwacha", 2),
    ("MXN", "MX$", "Mexican Peso", 2),
    ("MYR", "RM", "Malaysian Ringgit", 2),
    ("MZN", "MT", "Mozambican Metical", 2),
    ("NAD", "N$", "Namibian Dollar", 2),
    ("NGN", "₦", "Nigerian Naira", 2),
    ("NIO", "C$", "Nicaraguan Cordoba", 2),
    ("NOK", "kr", "Norwegian Krone", 2),
    ("NPR", "Rs", "Nepalese Rupee", 2),
    ("NZD", "NZ$", "New Zealand Dollar", 2),
    ("OMR", "ر.ع.", "Omani Rial", 3),
    ("PAB", "B/.", "Panamanian Balboa", 2),
    ("PEN", "S/", "Peruvian Sol", 2),
    ("PGK", "K", "Papua New Guinean Kina", 2),
    ("PHP", "₱", "Philippine Peso", 2),
    ("PKR", "₨", "Pakistani Rupee", 2),
    ("PLN", "zł", "Polish Zloty", 2),
    ("PYG", "₲", "Paraguayan Guarani", 0),
    ("QAR", "ر.ق", "Qatari Riyal", 2),
    ("RON", "lei", "Romanian Leu", 2),
    ("RSD", "дин.", "Serbian Dinar", 2),
    ("RUB", "₽", "Russian Ruble", 2),
    ("RWF", "FRw", "Rwandan Franc", 0),
    ("SAR", "﷼", "Saudi Riyal", 2),
    ("SBD", "SI$", "Solomon Islands Dollar", 2),
    ("SCR", "₨", "Seychellois Rupee", 2),
    ("SDG", "ج.س.", "Sudanese Pound", 2),
    ("SEK", "kr", "Swedish Krona", 2),
    ("SGD", "S$", "Singapore Dollar", 2),
    ("SHP", "£", "Saint Helena Pound", 2),
    ("SLE", "Le", "Sierra Leonean Leone", 2),
    ("SOS", "Sh", "Somali Shilling", 2),
    ("SRD", "Sr$", "Surinamese Dollar", 2),
    ("SSP", "SS£", "South Sudanese Pound", 2),
    ("STN", "Db", "Sao Tome and Principe Dobra", 2),
    ("SVC", "₡", "Salvadoran Colon", 2),
    ("SYP", "£S", "Syrian Pound", 2),
    ("SZL", "E", "Swazi Lilangeni", 2),
    ("THB", "฿", "Thai Baht", 2),
    ("TJS", "SM", "Tajikistani Somoni", 2),
    ("TMT", "m", "Turkmenistani Manat", 2),
    ("TND", "د.ت", "Tunisian Dinar", 3),
    ("TOP", "T$", "Tongan Paanga", 2),
    ("TRY", "₺", "Turkish Lira", 2),
    ("TTD", "TT$", "Trinidad and Tobago Dollar", 2),
    ("TWD", "NT$", "New Taiwan Dollar", 2),
    ("TZS", "TSh", "Tanzanian Shilling", 2),
    ("UAH", "₴", "Ukrainian Hryvnia", 2),
    ("UGX", "USh", "Ugandan Shilling", 0),
    ("USD", "$", "US Dollar", 2),
    ("UYU", "$U", "Uruguayan Peso", 2),
    ("UZS", "soʻm", "Uzbekistani Som", 2),
    ("VED", "Bs.D", "Venezuelan Digital Bolivar", 2),
    ("VES", "Bs.S", "Venezuelan Bolivar", 2),
    ("VND", "₫", "Vietnamese Dong", 0),
    ("VUV", "VT", "Vanuatu Vatu", 0),
    ("WST", "WS$", "Samoan Tala", 2),
    ("XAF", "FCFA", "Central African CFA Franc", 0),
    ("XCD", "EC$", "East Caribbean Dollar", 2),
    ("XCG", "Cg", "Caribbean Guilder", 2),
    ("XOF", "CFA", "West African CFA Franc", 0),
    ("XPF", "CFPF", "CFP Franc", 0),
    ("YER", "﷼", "Yemeni Rial", 2),
    ("ZAR", "R", "South African Rand", 2),
    ("ZMW", "ZK", "Zambian Kwacha", 2),
    ("ZWG", "ZiG", "Zimbabwe Gold", 2),
)
# fmt: on

BY_CODE: dict[str, tuple[str, str, str, int]] = {row[0]: row for row in CURRENCY_TABLE}

# The most used currencies, in the order pickers show them first (the 40 the app offered before every ISO code).
COMMON = (
    "USD", "EUR", "GBP", "INR", "JPY", "CNY", "AUD", "CAD", "CHF", "SGD", "HKD", "NZD", "AED", "SAR", "ZAR", "BRL",
    "MXN", "SEK", "NOK", "DKK", "PLN", "RUB", "TRY", "KRW", "IDR", "MYR", "THB", "PHP", "VND", "PKR", "BDT", "LKR",
    "NPR", "EGP", "NGN", "KES", "ILS", "ARS", "CLP", "COP",
)  # fmt: skip
_RANK = {code: i for i, code in enumerate(COMMON)}

# Every currency for a picker: the common ones first, then the rest by code.
ORDERED: tuple[tuple[str, str, str, int], ...] = tuple(
    sorted(CURRENCY_TABLE, key=lambda row: (_RANK.get(row[0], len(COMMON)), row[0]))
)


def known(code: object) -> bool:
    """A currency code this app knows (upper case, three letters, in the table)."""
    return isinstance(code, str) and code in BY_CODE


def name_of(code: str) -> str:
    return BY_CODE[code][2] if code in BY_CODE else code


def symbol_of(code: str) -> str:
    return BY_CODE[code][1] if code in BY_CODE else code


def minor_units(code: str) -> int:
    return BY_CODE[code][3] if code in BY_CODE else 2
