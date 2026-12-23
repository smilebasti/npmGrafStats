# Changelog npmPlus

### Not planned features
- analyse fallback/default/error logs
- grafana 10.1 missle map (route feature only one and not multiple possible)

## plus-v4.1.1
- support the new NPMplus access log format (since NPMplus 2026-12-19-r1 / 2.15.1: one size column, quoted referer and user agent, more fields at the end). Nothing was written to InfluxDB with the new format; the old format keeps working (#67)
- AbuseIPDB: one lookup per IP at a time (shared code with npmGrafStats; NPMplus has one combined log, so this rarely mattered here)
- AbuseIPDB: API errors are cached too: 4xx (e.g. 422 for an address AbuseIPDB cannot check) for the cache time, timeouts/5xx for 1 hour – before, every request of such an IP called the API again
- hourly log line with today's AbuseIPDB statistics (api_calls, cache_hits, errors, skipped_rate_limit)

## plus-v4.1.0
- add `ABUSEIP_CACHE_TTL_HOURS` env var to set the AbuseIPDB cache time in hours (default: 48, unchanged)
- AbuseIPDB: on rate limit (HTTP 429) pause lookups until the limit resets instead of calling the API (and logging a warning) for every request
- AbuseIPDB: expired cache entries are now purged hourly, not only on container start
- log files of newly created hosts are picked up within 60s without a container restart (read from their first line)
- version in the startup log now comes from the git tag
- remove Portainer from the docker-compose.yml example (not needed for npmGrafStats)

## plus-v4.0.0
- released as plus-v4.0.0-rc1 only, first final v4 release is plus-v4.1.0
- complete rewrite from shell scripts to Python with threading
- 1 thread per logfile, persistent GeoIP readers + InfluxDB connection
- SQLite WAL-mode cache for AbuseIPDB (replaces JSON, auto-migration)
- compiled regex replaces grep/awk/cut subprocess chains
- structured logging with Python logging module
- graceful shutdown on SIGTERM/SIGINT
- smaller Docker image (no bash, grepcidr, curl, gcc needed)
- add LOG_LEVEL env var (default: INFO, supports DEBUG/WARNING/ERROR)
- add VERBOSE_LOGGING env var (default: FALSE, logs every request like the original)

- skip NPMplus internal healthcheck lines (UA `NPMplus/healthcheck`)
- 127.0.0.0/8 loopback now classified as internal alongside RFC1918 / link-local / ULA
- no upstream/target IP in NPMplus logs: `Target` tag/field is now written as `-`
- handle copytruncate-style log rotation (detect file truncation, re-read from offset 0)
- run container as root by default: NPMplus stores `/data/logs` as `drwx------ root` so non-root users could not even traverse the directory
- log_watcher now warns every 60s when the log path is missing or unreadable instead of looping silently

## plus-v3.1.2
- update Readme
- move maintainer lable to published image

## plus-v3.1.1
- add major docker tag to avoid breacking change (ex. v3-arm)
- cleanup ci build process and avoid seperate Docker-Arm File
- remove arm version tags as they are not necessary for the build process anymore (latest-arm will continue)

## plus-v3.1.0
- add the extraction of the Browser, Browser Version and OS
- update Grafana Dashboard to show Bowser, Browser Version and OS (still missing)
- add Supply chain attestations with Provenance attestations
- use non root user in docker image
- fixes Grafana ID: With Filter 18826 and No Filter 24693

## plus-v3.0.2
- fix json import

## plus-v3.0.1
- fix grafana dashboard

## plus-v3.0.0
- internal ipv6 (see #56 thanks @priyankub)
- cache abuseipdb (see #56 thanks @priyankub) !Cache can corrupt if write is interupted. Run docker compose down before directly running docker compose up after pull!
- posiblity to use multiple log files (see #56 thanks @priyankub)
- add status code (see #53 thanks @gitwasi)
- fix monitoringips grepcidr (see #41 thanks @pittbull)
- added lenght (transferd bytes)
- added option to read Influx token and Abuseipdb key from a file (see #52 thanks @emerick-biron)
- updated Grafana Dashboard

## plus-v2.4.3
- add cidr notation in monitoringips.txt file (see #45 thanks @pitbull)
- make the docker file a multi stage build
- optimize speed with background processes

## plus-v2.4.1
- create Branch npmPlus-main
- remove targetip (not availlable)
- remove redirection (no seperation)
- update docker-compose file
- change container tags to plus-latest and similar
- change log following

## v2.4.1
- add AbuseIPDB check to container (not included in Grafana Dashboard, add manually) Thanks to @maxdd in #38 and #39

## v2.4.0
- add ASN as optional feature see #32 and #33 thanks to @maxdd
- added ASN to Grafana
- added no filter Grafana Dashboard #20121

## v2.3.2
- Grafana Dashboard added Filter
- Fix spelling in Readme
- add ghcr.io to documentation
- add second Dockerfile for arm images as Dockerfile now uses python:3-slim and its not working with arm/v7

## v2.3.1
- fix stop working after some time #2 (close client connection and use tail -F instaed of tail -f)
- add github registry as alternative ghcr.io/smilebasti/npmgrafstats
- add docker-compose restart: unless-stopped

## v2.3.0
- add arm/v7 and arm64/v8 image (see #11 and thanks to @Gyarbij with #12)
- fix timezone issue (Thanks to Im1Random https://www.reddit.com/r/nginxproxymanager/comments/1418ae1/comment/jn0pizn/?)
- create an option to see stats of internal domain-calls (see #14)
  (option INTERNAL_LOGS and MONITORING_LOGS see more in Installation wiki)
- remove HOME_IPS to get IP automatically (see #15)
- added a license
- Grafana dashboard now uses the default bucket as source which gets set during the Grafana Influx datasource setup (see #14)
- Grafana dashboard add Internal IPs , Montioring Ips count and other panels
- Change Latitude and Longitude to latitude and longitude for easier future Grafana panels

## v2.2.1
- add option REDIRECTION_LOGS='ONLY' for only redirection logs analysis
- add version to startup logs
- add an external list of ip's to be excluded for exclusion of monitoring ip's
- move HOME_IPS to internal domain

## v2.2.0
Removes duplicate logs of the same Connection in case of a restart of NpmGrafStats
- add time to influx measurement (see #7)
- convert [30/May/2023:14:16:48 +0000] to 2009-11-10T23:00:00.123456Z RFC 3339
  - Timezone is not converted! Stays UTC

## v2.1.1
- fix redirection logs
- added Redirections and ReverseProxy Dashboard to Grafana
- fix Readme.md
- New Grafana ID 18826 (i accidentally the old one. Sorry)

## v2.1.0
- clean up Dockerfile
- print and set measurment name
- print 'data send' after influx send
- added sendredirectionips.sh for redirection logs (see #5)
- true statement for redirection logs
- removed NPMGRAF_HOME variable
- changed docker naming sheme to version number
- added internal-ip filter
- changed from sh to bash to use regex

## v2.0.0
### Dev info/changes made to original
To the Original Project following changes were made:
- the new log format and only the proxy-host*-access.log from NPM are used
- Domains now allow a "-" in the domain
- no subdomains or subdomains up to 3 levels extra (sub.sub.sub.domain.tld)
- the targeted internal ip is logged
- using influxdb v2

#### Detailed
- args parssed sendips.sh to Getipinfo.py: 1. Outside IP 2. Domain 3. length 4. Target IP
- These Domain only registered for me : .env.de, config.php.com(.de,.org)
- Add Domains to Dashboard
- Did NPM change the log format? -> to access.log
- exclude external Ip
- add apk grep for --line-buffered as not included in bash in busybox -> overflow -> process stopped
- upgrade to influx 2 - see project https://github.com/evijayan2/nginxproxymanagerGraf
