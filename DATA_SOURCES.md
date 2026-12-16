# Data attribution and licenses

Sideline uses the following published nflverse release datasets under **Creative Commons Attribution 4.0 International (CC BY 4.0)**:

- NFL game schedules/results: **Lee Sharpe / nfldata via nflverse**. Release: https://github.com/nflverse/nflverse-data/releases/tag/schedules
- Weekly team statistics: **nflverse / nflfastR and its credited data providers**. Release: https://github.com/nflverse/nflverse-data/releases/tag/stats_team
- Game-week injury reports: **nflverse and its credited data providers**. Release: https://github.com/nflverse/nflverse-data/releases/tag/injuries

Dataset publisher: https://github.com/nflverse/nflverse-data

License: https://creativecommons.org/licenses/by/4.0/

Publisher's licensing guidance: https://github.com/nflverse#licensing

Stadium coordinates are drawn from [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) (CC0). Outdoor US game forecasts come from the open [National Weather Service API](https://www.weather.gov/documentation/services-web-api). The app archives each retrieved kickoff forecast with its source URL and retrieval time. Forecasts are displayed for context and are not winner-model inputs.

Changes: team abbreviations are normalized; prior games are aggregated into rolling features and Elo ratings; game-week injury status counts and schedule-listed QB changes are added to the evaluated winner model; probabilities are converted into American odds with a configurable virtual margin. These transformations and predictions are Sideline's work. The injury rows do not have publication timestamps, and historical releases can be revised, so the backtest is not a full point-in-time audit. Schedule-listed QBs are projected, not confirmed starters. No endorsement or affiliation with nflverse, the NFL, NWS, Wikidata, or any team is implied.

Raw downloads, source URLs, content hashes, HTTP metadata, and retrieval times are stored in the ignored `backend/data/nflverse/` directory. Model outputs include version identifiers and training-data cutoffs. Raw datasets and generated artifacts are not committed by default.

No FTN / share-alike datasets, direct ESPN requests, bookmaker market feed, player images, or third-party team logos are used by this pipeline. A legacy ESPN identifier contained in nflverse's published schedule is used solely to match existing database records; the application does not contact ESPN.

This records the published dataset licenses, not a legal warranty concerning every upstream right or every use of the application.
