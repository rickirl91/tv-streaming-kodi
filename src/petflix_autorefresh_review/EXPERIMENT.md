# Automatic Catalogue shutdown review

## Second native Guest freeze

The marked native debug-logging attempt did not load Guest on screen. LAN watch saw the numeric prompt close by 22:11:03.674 UTC and then timed out through 22:15:46.112 UTC. The redacted marked previous-session report contains 793 parsed headers, 11 abort requests and 5 timeout matches. Four of the timeout rows are visible in the provided evidence.

| Service | Invoker | Abort requested (UTC) | Timeout (UTC) |
|---|---:|---|---|
| TMDb Movies | 6 | 22:11:10.923 | 22:11:15.939 |
| YouTube | 8 | 22:11:15.965 | 22:11:20.967 |
| Embuary Helper | 9 | 22:11:20.967 | 22:11:25.975 |
| Automatic Catalogue | 12 | 22:11:26.254 | 22:11:31.269 |

TMDb Movies also logged a worker wait after its abort notification. The visible sequence advanced within tens of milliseconds after notifying the Ross watchdog, and advanced 32 ms and 19 ms after notifying Catalogue Engine and Next Episode respectively. The observed progression provides no five-second timeout for those services in this window. The fifth timeout cannot be named from the supplied photos. The log does not identify a blocked operation or explain the continued freeze after the visible service stops.

## First-party candidate

The exact installed Automatic Catalogue 0.1.0 package matches the published ZIP. Its monitor waits are abort-aware, but once inside `tick` the scheduler does not consult the abort monitor. It reuses the Dynamic Catalogue public metadata transport with a 15-second socket timeout and a one-request limit. Its consent was enabled in the earlier private backup. The log does not establish that it was inside an HTTP request at the deadline.

Candidate 0.1.1~rc1 passes the existing abort callback into the automatic scheduler, checks it before catalogue work and transport, and avoids changing consent or status on shutdown. Automatic requests use a two-second socket timeout. Timeouts retain the scheduled retry interval and current catalogue. The manual Dynamic Catalogue path, exact discovery dependency checks, SQLite transaction rules, quotas, playback, parental policies and existing data are unchanged. The socket timeout covers transport inactivity and does not guarantee a two-second total deadline. It does not cancel an in-progress SQLite write or force a thread to exit.

Five focused local tests passed. The candidate is for scoped review only. No Xbox deployment, repeat transition or end-to-end fix is claimed. A supervised comparison should verify a successful automatic page load and clean service teardown while retaining consent, saved progress and the existing discovery schedule. The published original 0.1.0 is the rollback installer.
