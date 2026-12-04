# CAN.0 — Licence and terms evidence

What the two candidate sources' published terms allow, read on 2026-12-04. This records what the pages say, in
paraphrase; it is not legal advice, and the pages are the authority. Plan:
[CAN_CONTRACT_AND_SLICE_PLAN.md](CAN_CONTRACT_AND_SLICE_PLAN.md#can0--evidence-and-plan).

## 1. Bank of Canada daily exchange rates (candidate for CAN.2)

Pages read: [Terms of use](https://www.bankofcanada.ca/terms/),
[Valet API documentation](https://www.bankofcanada.ca/valet/docs) and
[Daily exchange rates](https://www.bankofcanada.ca/rates/exchange/daily-exchange-rates/).

| Question | What the pages say |
| :--- | :--- |
| May the data be used and copied, including commercially? | Yes. The terms let anyone use, copy, distribute and transmit website content freely, on the conditions below. Third-party content and the Bank's logo and banknote images are excepted. |
| Conditions | Name the Bank of Canada as the source and say if the data was changed, without implying endorsement; take due care that reproduced content is accurate; a user who sells content, or includes it in a paid service or a document for sale, must tell a prospective purchaser beforehand that it came from the Bank's website and is free there. |
| Request limits | The terms forbid circumventing limits on the number or frequency of requests, and name the Valet API. No numeric limit is stated on the pages read. |
| What the rate is | A daily average of aggregated price quotes from financial institutions, in Canadian dollars per one unit of the foreign currency. The terms call every rate "indicative", for statistical and analytical use only, not a benchmark for executing trades, with no accuracy guarantee. The terms name LSEG (formerly Refinitiv) as the source of the underlying data. |
| When it is known | Published once each business day by 16:30 Eastern Time, possibly later in unusual conditions. The API can lag publication briefly. The capture of 2026-12-04 shows each observation carries only its date, not a publication time. |
| History | The page points to separate historical noon and closing rates for dates before 2017. |
| Warranty | None. The Bank accepts no liability for errors, delay or unavailability. |

Reading for CAN.2:

- The licence permits use in this project. Attribution and the retained source name are required, and the notice
  condition applies only if rates are ever sold or included in something sold.
- A day's rate is an average over that day that is published after 16:30 Eastern Time, so it is usable as of the
  following calendar day at the earliest, unless the project records its own publication time. Provenance must record
  the rate's date, its source and the time it was fetched.
- The "indicative only" wording means a converted comparison must be labelled as using an indicative rate.
- A new outbound host needs its own decision ([C16](CAN_CONTRACT_AND_SLICE_PLAN.md#a1-decisions-c12-to-c17-approved-2026-11-25)).

## 2. OpenFIGI (candidate for CAN.1 linking)

Pages read: [API documentation](https://www.openfigi.com/api/documentation) and
[Terms of service](https://www.openfigi.com/docs/terms-of-service) (last updated 2018-11-27).

| Question | What the pages say |
| :--- | :--- |
| May the identifiers be used and stored? | Yes. The identifiers are dedicated to the public domain, free for any purpose, commercial or not, including copying, storing, modifying and redistributing. |
| Conditions | None on the identifiers. The FIGI and OpenFIGI marks may be used fairly to refer to the identifiers, without suggesting endorsement. Descriptions of securities are provided as is. |
| Access | A request to the mapping interface needs no key. Without a key: 25 requests per minute and 10 jobs per request. With a free key: 250 requests per minute and 100 jobs per request. Exceeding a limit returns a retry-after delay. |
| Warranty | None. Liability is capped at US$50. |

Reading for CAN.1:

- Storing the share-class FIGI beside a link is permitted. Using the live interface needs a new outbound host and its
  own decision (C16's rule applies to every new host).
- Ten jobs per request and 25 requests per minute without a key is ample for linking one ticker at a time.
- The capture found the Canadian and US listings of all ten issuers under the same share-class FIGI
  ([CAN0_EVIDENCE.md](CAN0_EVIDENCE.md), question 4).
