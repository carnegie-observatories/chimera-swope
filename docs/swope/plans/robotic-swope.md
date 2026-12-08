# Robotic Swope: unattended CCD imaging with chimera

Draft, 2026-12-07. Scope: the Swope 1 m telescope at Las Campanas with its direct CCD camera. Henrietta is out of scope.

## Context

At Swope the observer is also the telescope operator. They turn the key, take the mirror cover off by hand, open the dome, watch the weather, pick the targets and close when conditions go bad. Nothing in the telescope control system (TCS) closes the dome on its own.

chimera is the observatory control system that made T80S at Cerro Tololo a robotic telescope, and it has run the 40 cm telescope at Observatório do Pico dos Dias (OPD) in Brazil since July 2026. `chimera-swope` already wraps the Swope TCS and the CCD application as chimera instruments, so the controllers that run those two telescopes can be pointed at Swope.

### What stands between Swope and unattended nights

| Blocker | Today | What removes it |
| --- | --- | --- |
| Mirror cover | Removed and replaced by hand, with the platform raised | A person at fixed times each day, until the automatic cover exists (STI-973, in design) |
| No automatic close | The TCS has no weather, rain or Sun interlock, and it does nothing when a client disconnects | chimera-supervisor for normal operation, plus a separate watchdog that can only close |
| Power-up and fault recovery | Key switch, "Console Power ON" button, E-stop resets and TCS restarts need a person | Leaving the console powered between nights (an operations decision) and a TCS command that clears a hard fault |
| Cloud detection | The site weather service has no cloud sensor for Swope | A cloud sensor at Swope, or a transparency number from the all-sky camera. Until then clouds cost data, and the rain gauge covers rain |
| CCD application | Its TCP server starts only after someone clicks Startup. It has no abort and returns no error or file name | Small changes to the Swope app, or its planned WebSocket service |
| Dome flats | The lamp is a manual box | Twilight flats with chimera-skyflat |
| Driver trust | `chimera-swope` takes the TCS's `ok:true` as success | Reading the state back after every command (phase 1 of the work plan) |

### Recommended target

The first goal should be a remote-attended Swope: nobody in the control room at night, one person on call by phone, and the day crew handling the mirror cover before sunset and after sunrise. chimera decides when to open, what to observe and when to close. Fully unattended operation comes later and depends on three things chimera cannot provide: the automatic cover, a way to close the dome that survives the loss of the chimera computer, and cloud sensing.

## What chimera is

chimera is an observatory control system written in Python and developed in the open at [astroufsc/chimera](https://github.com/astroufsc/chimera). Chapter 2 of the thesis (Schoenell 2017, section 2.6) describes a design that is still in place. Every device and every high-level task is an object. A manager publishes those objects on the network, and any object can call any other through a proxy, on the same computer or on another one.

The thesis groups the objects in layers (its Fig. 2.4, redrawn here).

- The core holds what every object shares: the manager, remote calls, events, configuration, coordinates and time.
- Instruments define one standard interface per kind of device. Every camera has `expose` and every dome has `open_slit`. Optional features are optional methods.
- Drivers translate that interface into the vendor's protocol. For Swope the driver speaks the TCS's JSON.
- Controllers do the astronomy: run a queue, focus, check the pointing, take flats, supervise the night. They use only the standard interfaces, so the same controller runs on any telescope.

```mermaid
flowchart TB
    CTRL["Controllers: hardware-agnostic tasks<br/>Supervisor, RobObs, Scheduler, Autofocus, PointVerify, sky flats"]
    CORE["Core<br/>Manager: publishes every object on the bus"]
    INST["Instruments: one standard interface per device type<br/>Telescope, Dome, Camera, FilterWheel, Focuser, WeatherStation"]
    DRV["Drivers: vendor protocols<br/>TCS JSON, OpenTPL, TheSkyX, PWI4, serial lines"]
    HW["Hardware"]
    CTRL <-->|"instrument calls and events"| CORE
    CORE <-->|"interface methods"| INST
    INST <-->|"vendor protocol"| DRV
    DRV <-->|"Ethernet, serial, USB"| HW
```

Because controllers see only interfaces, replacing a camera or a whole telescope leaves them untouched, so the supervisor and the queue that run OPD can be reused at Swope.

### What changed since the thesis

| | chimera in the thesis (1.0, 2017) | chimera now (0.2, 2026) |
| --- | --- | --- |
| Language | Python 2 | Python 3.13 or newer |
| Remote calls | Pyro remote objects | chimera's own message bus on nng sockets, with msgspec encoding |
| Method names | `slewToRaDec`, `getProxy` | `slew_to_ra_dec`, `Proxy(...)` |
| Device code | Moving out of the core into plugins | Every device is a plugin (`chimera-swope` is one) |
| Supervisor rules | YAML loaded into a database | YAML checklist files read from a directory |
| Robotic queue | Part of chimera-supervisor | Its own package, `chimera-robobs` |

### Addresses and calls

Every object has an address of the form `host:port/Class/name`. `/Telescope/0` means "the first telescope on this manager". A client starts a bus, asks for a proxy and calls methods on it, as in the thesis's Appendix D but with the current names:

```python
from concurrent.futures import ThreadPoolExecutor
from chimera.core.proxy import Bus, Proxy

bus = Bus("tcp://127.0.0.1:9100")
pool = ThreadPoolExecutor()
pool.submit(bus.run_forever)

telescope = Proxy("127.0.0.1:4242/Telescope/0", bus)
ra, dec = telescope.get_position_ra_dec()
telescope.slew_to_ra_dec(ra, dec)

bus.shutdown()
pool.shutdown()
```

The same calls are available from the shell through `chimera-tel`, `chimera-cam`, `chimera-dome`, `chimera-focus`, `chimera-filter`, `chimera-weather` and `chimera-sched`. For example, `chimera-dome --open-slit` opens the dome and `chimera-sched --new -f queue.yaml --start` loads and runs a queue.

### The scheduler

The Scheduler controller executes programs. A program is an ordered list of actions (`point`, `expose`, `autofocus`, `autoflat`, `pointverify`, `autoguide`, `operator`) written in YAML:

```yaml
programs:
  - program:
    name: SN field 12
    pi: Example
    priority: 1
    actions:
      - action: point
        ra: "09:28:41.6"
        dec: "-12:09:55.8"
        epoch: "J2000"
      - action: expose
        filter: r
        frames: 3
        exptime: 120
        image_type: OBJECT
        object_name: SN field 12
```

The scheduler runs what is in its queue and reports each program as OK, ABORTED, ERROR or SKIPPED. Choosing what goes into the queue is RobObs's job, and deciding whether the dome may be open is the Supervisor's.

## chimera at T80S

T80S is the 0.8 m telescope of the S-PLUS survey at Cerro Tololo. It was installed in November 2014 and commissioned during 2015 and 2016 (thesis, section 2.8). Every device was bought to be controlled over the network, which is the main difference from Swope.

| Subsystem | Hardware (thesis, sections 2.2 to 2.5) | chimera plugin |
| --- | --- | --- |
| Telescope | 0.8 m f/4.3 Ritchey-Chrétien by AMOS and ASTELCO, M2 on a hexapod, motorized cover | chimera-astelco (OpenTPL) |
| Dome | 6 m ASH dome with ACE SmartDome controller, slit and flap | chimera-astelco |
| Camera | T80SCam: Spectral Instruments 1100S, 9232 x 9216 pixels, 0.55 arcsec per pixel, two 7-position filter wheels, Bonn shutter | chimera-t80cam (Beckhoff PLCs) |
| Fans and lamps | Two 2 hp dome extractor fans, an M1 fan, flat and building lamps | chimera-commandersk, chimera-schneiderotb |
| Weather | Vaisala WXT520, AAG Cloud Watcher, LCOGT station, Blanco 4 m station and seeing monitor | chimera-vaisala, chimera-aagcloudwatcher, chimera-ctioenviroment |

On top of the drivers ran the controllers described in section 2.7 of the thesis: chimera-autoalign (M2 alignment and focus from defocused images), chimera-pverify (pointing check by plate solving), chimera-skyflat (twilight flats with a fitted exposure-time curve), chimera-qc (image quality as frames arrive) and chimera-supervisor, which the thesis calls the night assistant of a classical observatory.

The T80S configuration files spread chimera over several hosts: one manager for telescope, dome and focuser, one for the camera, one for the weather station, and one for the supervisor with the scheduler, RobObs and the calibration controllers. The supervisor reached every device through proxies.

```mermaid
flowchart TB
    WX["Weather stations, in priority order<br/>1. T80S mast: Vaisala and cloud sensor<br/>2. LCOGT station<br/>3. Blanco 4 m station, with seeing"]
    OP(["People, by Telegram"])
    subgraph OCS["chimera, on several hosts"]
        SUP["Supervisor"]
        ROB["RobObs"]
        SCH["Scheduler"]
        CTL["AutoAlign, PointVerify, sky flats, QC"]
        SUP -->|"start and stop"| ROB
        ROB -->|"next program"| SCH
        SCH --> CTL
    end
    HW["Hardware, all on Ethernet<br/>ASTELCO telescope, hexapod and cover<br/>ASH dome with slit and flap<br/>T80SCam with filters and shutter<br/>Dome fans, M1 fan, lamps"]
    WX --> SUP
    SUP <--> OP
    SUP -->|"open, close, park, fans"| HW
    SCH -->|"point and expose"| HW
    CTL --> HW
```

### How a T80S night ran

The production rules are kept as 33 legacy files in `t80s_scripts/supervisor/` and as a converted example in `chimera-supervisor/docs/examples/t80s/`. In order:

1. Two hours before sunset the supervisor unparked the telescope, opened the slit, turned the dome away from the Sun, switched the extractor fans on, opened the mirror cover and sent a webcam photo. Opening early lets the optics reach ambient temperature. The thesis reports M1 settling about 2 °C above M2 with this routine and no air conditioning.
2. Around sunset the scheduler took sky flats.
3. About half an hour before the end of evening twilight it opened the dome flap, switched the fans off and started RobObs.
4. RobObs fed the scheduler one program at a time for the rest of the night.
5. Six minutes after sunrise the supervisor stopped everything, closed the cover and the slit, turned the dome to azimuth 90, parked, locked the dome with the key `sunup` and queued bias frames. No rule released that key, so a person unlocked the dome every afternoon.

### T80S weather limits

| Quantity | Close (thesis, section 2.4.3) | Reopen (thesis) | In the production files |
| --- | --- | --- | --- |
| Sky transparency | below 35% | above 40% for 15 min | same; the lock is on the site |
| Humidity | 85% | below 70% for 30 min | closes at 85%; the key was released by hand |
| Dew point | within 3 °C of ambient | more than 5 °C away for 30 min | closes at 4 °C; reopens at 5 °C for 30 min |
| Wind | 16 m/s | below 13 m/s for 1 h | closes at 16 m/s; the key was released by hand |

The T80S dome driver read the slit position from the dome hardware, so the supervisor knew the real state after a restart. The weather came from stations owned by three institutions, so one failed network path did not blind the telescope. The humidity, wind and morning locks were released by a person, which kept a human in the reopening decision.

## chimera at OPD: the LNA 40 cm

The OPD 40 cm is the most recent chimera installation and the closest model for Swope, because it runs the current chimera 0.2 with supervisor 2.0 and the separate RobObs. Its deployment lives in the `lna40` repository. What follows describes that repository's working tree on 2026-12-07, which has uncommitted changes and may differ from what is running on the telescope computer.

| Subsystem | Hardware | chimera plugin |
| --- | --- | --- |
| Mount | Paramount ME, through TheSkyX | chimera-bisque |
| Optical tube | PlaneWave CDK17: focuser, rotator, M1 fan through PWI4 | chimera-pwi |
| Camera | QHY600 with an FLI filter wheel | chimera-qhy, FLI driver |
| Dome | LNA dome with a serial controller. The dome is also the flat lamp | chimera-lna (`DomeLNA`) |
| Weather | OPD weather station (HTTP) and an AAG Cloud Watcher (data file) | chimera-lna (`OpdWeather`), chimera-aagcloudwatcher |

Everything runs in one chimera process on one Linux computer, started by systemd with `Restart=on-failure`. The start script waits up to ten minutes for TheSkyX and PWI4, which run inside a desktop session, before it launches chimera.

```mermaid
flowchart TB
    WX["Weather<br/>Station 0: OPD station. Humidity, wind, temperature<br/>Station 1: AAG Cloud Watcher. Transparency and rain"]
    OP(["People, by Telegram"])
    subgraph HOST["One chimera process under systemd"]
        SUP["Supervisor, 14 checklist files"]
        ROB["RobObs, 10 projects"]
        SCH["Scheduler"]
        CTL["Autofocus, AutoSkyFlat, image transfer"]
        SUP -->|"start and stop"| ROB
        ROB -->|"next program"| SCH
        SCH --> CTL
    end
    HW["Hardware<br/>Paramount ME via TheSkyX<br/>Focuser, rotator and M1 fan via PWI4<br/>QHY600 and FLI filter wheel<br/>Dome on a serial line"]
    WX --> SUP
    SUP <--> OP
    SUP -->|"open, close, park"| HW
    SCH -->|"point and expose"| HW
    CTL --> HW
```

### An OPD night

The supervisor evaluates its checklist every 50 seconds.

1. During the day it runs the planning script, which rebuilds the RobObs queue and sends two plots by Telegram: what was observed last night and what is planned for tonight.
2. Three hours before sunset it switches the dome lamp on, takes a frame and checks from the count rate that light reaches the camera, which shows the mirror cover is off.
3. One hour before sunset it releases the morning lock. If the site and dome flags allow it, it unparks, opens the slit, starts dome tracking, sends a photo and starts RobObs.
4. RobObs takes twilight flats, then science programs, with focus runs at set times.
5. Shortly before sunrise, after the morning flats, the supervisor stops RobObs. At sunrise it closes, locks the dome with `sunup`, parks and queues bias frames.
6. A fixed clock rule closes and locks at 05:30 local time whatever else happened.

### OPD weather limits

| Quantity | Close or lock | Release | Locked object and key |
| --- | --- | --- | --- |
| Humidity | above 98% | below 97% for 15 min | dome, `humidity` |
| Wind | above 16 m/s | below 13 m/s for 1 h | dome, `wind` |
| Transparency | below 35% | above 40% for 15 min | site, `transparency` |
| Rain | first drop | dry for 30 min | site, `rain` |
| No fresh data from station 0 | data older than 10 min | data flowing again | dome, `weather_stale` |

A transparency lock at night stops observing and leaves the dome open, so a passing cloud costs minutes and no dome cycle. A rule that closes after 30 minutes of continuous cloud exists and is switched off in the production files.

### What the first months at OPD taught

Each row is an incident recorded in `lna40/docs/PENDING_ISSUES.md`, in the checklist comments, or in the development session history, with the rule that came out of it.

| Date (2026) | What happened | Outcome |
| --- | --- | --- |
| July 15 | A station returned NaN and the comparison "NaN above 98" was silently false | NaN now means "this station does not measure this" and the next station is asked. A stale safety station closes the dome |
| July 21 | After a restart the scheduler flag still read `operating`, and every opening rule waited on it all night | The scheduler and RobObs flags reset to `ready` when chimera starts |
| July 23 | One dome call hung and blocked every other call on the bus | Open (issue 31): the bus has no server-side timeout |
| July 23 | TheSkyX crashed and the rest of the night was lost with no message | Open (issue 62): nothing outside chimera watches the host |
| July 24 | A 3.5 minute station dropout also took the humidity and wind keys, which need 15 min and 1 h to release | Close rules are tied to fresh data. A dropout locks only through `weather_stale` |
| July 25 | After `stop_all` the camera kept exposing on a closed dome for more than 150 frames | Open (issue 19): stopping a running program is unreliable |
| July 25 | A `for:` timer placed behind another condition fired on a six-hour-old timestamp | `for:` conditions go first in an item |
| July 26 | A dome serial timeout killed an exposure | The dome driver retries forever. Only a failed `close_slit` raises an error |
| July 30 | `after: sunset -1h` alone is true all night. At 05:31 it released the morning lock and the dome reopened | Every time window has two bounds |
| August 4 | The computer dropped off the network. No weather monitoring and no automatic close for the outage | Open: needs something outside the host |
| August 29 | The rain sensor showed rain at 76% humidity and no rule read it | The `rain` condition. The slit closes before anything else |

The OPD dome driver keeps the slit state in a software flag. After a restart with the slit open, chimera believes it is closed and skips the close. The Swope driver has to read the limit switches.

## Supervisor, RobObs and Scheduler

A classical observatory has a telescope operator, an observer and the instrument itself. chimera splits the work the same way.

| Role | Classical observatory | chimera | What it decides |
| --- | --- | --- | --- |
| Is it safe, and is the telescope ready? | Telescope operator, night assistant | Supervisor | Opening, closing, parking, locking, who to call |
| What do we observe next? | Observer with a target list | RobObs | Which program is best right now |
| Carry out the observation | Observer at the instrument console | Scheduler | Nothing. It runs the actions of the program it is given |

The three never share state directly. The Supervisor starts and stops RobObs through a proxy call. RobObs adds one program to the Scheduler and waits for it to finish. Because of this, the Supervisor can stop the night without knowing anything about the science queue, and RobObs can be developed without touching safety.

### The Supervisor

The Supervisor is a loop. On every cycle it reads the time, the weather and its own flags, walks through a checklist and runs the responses of every item whose conditions are all true. The checklist is a directory of YAML files.

```yaml
close_on_wind:
  description: Wind above 16 m/s -> close everything and lock (key wind)
  conditions:
    - condition: wind_speed
      above: 16
    - condition: flag
      instrument: dome
      not_locked_with_key: wind
  responses:
    - action: dome
      do: close_slit
    - action: stop_all
    - action: lock
      instrument: dome
      key: wind
```

Conditions in an item are joined by AND and evaluated in order. An OR is written as two items. By default an item fires once, when its conditions go from false to true. `run: always` makes it fire on every cycle while they hold. `on_error: continue` runs the remaining responses after one fails, which is what a close-down list needs. `on_error: abort` stops at the first failure, which is what an opening list needs. An item with no conditions is a procedure that a person starts by hand.

#### Flags and lock keys

The Supervisor keeps one flag for each of `site`, `dome`, `telescope`, `camera`, `scheduler` and `robobs`. The flags live in a small SQLite file and survive a restart, except those of the scheduler and RobObs, which reset to `ready` when chimera starts.

```mermaid
stateDiagram-v2
    [*] --> unset
    unset --> ready: first set
    ready --> operating: slew or program begins
    operating --> ready: tracking stops or program ends
    ready --> close: park, end of night
    operating --> close: stop_all
    close --> ready: unpark, or a rule sets ready
    ready --> lock: locked with a key
    close --> lock: locked with a key
    lock --> close: last key released
    operating --> error: program ends in ERROR
    error --> ready: cleared by a person or a recovery item
```

A lock always carries a key, and the key names the reason: `wind`, `humidity`, `rain`, `sunup`, `operator`. Several keys can hold the same object at once. Releasing the wind key while the humidity key is still held changes nothing. The object leaves `lock` only when the last key is gone. It then goes to `close`, and a rule or a person has to set it to `ready`. A rule that tries to set a locked object to `ready` is refused.

Opening is the one action the Supervisor guards itself. `open_slit`, `open_flap` and `open_cover` are refused unless both the object's flag and the `site` flag are `ready` or `operating`. Closing is always attempted, whatever the flags say.

#### What the Supervisor can do

| Action | Effect |
| --- | --- |
| `dome` | open or close slit and flap, track the telescope, stand, slew to an azimuth or away from the Sun |
| `telescope` | unpark, park, open or close cover, stop tracking, slew |
| `fan`, `lamp` | switch any chimera switch on or off |
| `set_flag`, `lock`, `unlock` | change the flag board |
| `scheduler`, `robobs` | start or stop them. `robobs` also has `wake` |
| `stop_all` | set the scheduler flag to `close`, stop RobObs, stop the Scheduler, stop tracking. It never raises and it does not close the dome |
| `configure_scheduler` | replace the queue with a YAML file, used for calibrations |
| `notify`, `send_photo`, `ask_operator` | talk to people |
| `run_script` | run a shell script. A non-zero exit is reported with the script's output |

It also listens to chimera events. A slew sets the telescope flag to `operating`. Tracking that stops for an abnormal reason is announced, and "object too low" runs the `on_object_too_low` item. A program that ends in ERROR sets the scheduler flag to `error` and runs `on_scheduler_error`.

#### Talking to people

Notifications and commands go through Telegram today. The bot accepts `list`, `run`, `info`, `lock`, `unlock`, `reload` and `help`, and only from the chat ids listed in the configuration. The notifier and the command reader are separate classes, so another channel such as Slack can be added without touching the engine. The same commands exist on the command line: `chimera-supervisor info`, `run`, `lock`, `unlock`, `reload`, and `validate` for checking a checklist file before it is loaded.

### RobObs

RobObs keeps its own database of projects, targets and observing blocks. Each block has constraints (maximum airmass, minimum Moon distance, Moon brightness, maximum seeing) and each project names a scheduling algorithm.

| Algorithm | Use |
| --- | --- |
| `higher` | observe each target when it is highest in the sky |
| `extinction_monitor` | standard stars spread over airmass |
| `timed` | observations at given times, such as focus runs, occultations and transits |
| `recurrent` | revisit a target every N days |
| `time_sequence` | a long continuous sequence on one field |
| `skyflat` | twilight flats in the right window |

During the day, `chimera-robobs make-queue` turns blocks into candidate programs with time slots. At night the controller waits for the Scheduler to go idle and then:

1. Picks the best program whose constraints hold now and whose block can finish before dawn.
2. Converts it into a Scheduler program and wakes the Scheduler.
3. Waits. When the program ends it stops telescope tracking, records the result and starts again.

If nothing is observable, it retries after five minutes and leaves the telescope where it is. Parking is the Supervisor's job. A set number of consecutive program errors (three at OPD) stops RobObs, on the reasoning that the hardware or the sky is unusable and a person should look. RobObs refuses to run anything but twilight calibrations before the end of astronomical twilight. It does not check clouds or weather.

The RobObs README still says the package needs on-sky validation before production use. That validation is happening at OPD, and several open issues there concern RobObs (for example issue 79, where a short alternate program can win over a higher-priority one).

### How a night is shared

```mermaid
sequenceDiagram
    autonumber
    participant W as Weather stations
    participant S as Supervisor
    participant R as RobObs
    participant Q as Scheduler
    participant T as Telescope, dome and camera
    participant P as Person on call
    Note over S: every cycle, read time, weather and flags
    S->>T: after sunset, unpark, open slit, dome track
    S->>R: start
    S->>P: dome open, with a photo
    loop until the Supervisor stops the night
        R->>R: pick the best program for now
        R->>Q: add program and wake
        Q->>T: point, focus, expose
        T-->>Q: frames
        Q-->>R: program ended OK, ERROR or ABORTED
    end
    W-->>S: wind above the limit
    S->>T: close slit
    S->>R: stop_all
    S->>S: lock dome with key wind
    S->>P: closed on wind
    W-->>S: wind below the limit for 30 min
    S->>S: release key wind
    S->>T: open slit again
    S->>R: start
    Note over S: morning twilight
    S->>R: stop_all
    S->>T: close slit, park
    S->>S: lock dome with key sunup
```

| Decision | Supervisor | RobObs | Scheduler | Person |
| --- | --- | --- | --- | --- |
| Open the dome or the cover | yes, if no key holds | no | no | can lock, and can run an opening procedure that the flags still guard |
| Close the dome | yes, always allowed | no | no | yes |
| Start and stop the queue | yes | stops itself after repeated errors | no | yes |
| Choose the next target | no | yes | no | by editing the queue |
| Move the telescope to a target | no | no | yes | no, unless in manual mode |
| Park | yes | no | no | yes |
| Release a weather lock | yes, by rule | no | no | yes |

## Swope today

```mermaid
flowchart TB
    OBS(["Observer"])
    subgraph CR["Control room"]
        TPS["TPS on Windows: telescope GUI"]
        APP["Swope CCD app on a Mac: camera, filters, focus, telescope window"]
    end
    TCS["Swope-TCS on a Raspberry Pi. JSON over TCP port 50000"]
    subgraph TEL["Telescope and dome"]
        DRV["RA and Dec drives on CAN bus"]
        PLC["Dome PLC: rotation, shutter, windscreen, lights, platform sensor"]
        FOC["Focus and tube fans"]
        GDR["Guider"]
    end
    CCD["CCD server and dewar"]
    ENV["env-api: site weather and seeing"]
    HAND["By hand: key switch, Console Power, mirror cover, platform, flat lamp, E-stops"]
    OBS --> TPS
    OBS --> APP
    OBS --> HAND
    TPS --> TCS
    APP --> TCS
    APP --> CCD
    TCS --> DRV
    TCS --> PLC
    TCS --> FOC
    TCS <--> GDR
    ENV -->|"refraction only"| TCS
    ENV -->|"advisory display"| APP
    HAND --> TEL
```

### The observer's night

| Step | How it is done today | Can software do it now? |
| --- | --- | --- |
| Power up | Turn the "TCS and Console Enable" key, press "Console Power ON" | No. The TCS can enable the drives with `POWER_ON` only once the key has supplied 24 V |
| Remove the mirror cover | Slew to the cover position, raise the platform with the hand paddle, lift the cover off, lower the platform | No |
| Open | Tube fans on, windscreen down, open the shutter with the telescope away from the zenith, start tracking and dome tracking | Yes, all TCS commands |
| Set the pointing | Center a bright star near the zenith and press CSet | Partly. `CSET` is a command. Finding and centering the star needs plate solving |
| Focus | Focus model from temperature and airmass, or a focus sequence in the Swope app | Yes. The Swope app has `focus_auto` and a focus model |
| Dome flats | Flat position, lamp switched on at a manual box | No (the lamp) |
| Watch the weather | By eye and from the weather page | No rule exists in any software |
| Observe | Target list, slew, expose | Yes |
| Close | Tracking off, close the shutter, windscreen up, cover position, cover on, park, dome to 180, fans and lights off, power off | Yes, except the cover and the power |

### What the TCS enforces

The TCS source (`Swope-TCS`, version 1.2.0 in the local checkout; the telescope runs 1.2.1) shows these protections. File and line references are in `docs/plans/telescope_control.md` of the Swope app repository.

| Protection | Behavior |
| --- | --- |
| Slew precondition | `SLEW` is accepted only with a valid target, the platform down and the drives initialized |
| Slew limits | The motion code refuses a slew when the telescope or the target is below 15 degrees, the target is south of declination -89, the telescope is more than 7 h from the meridian, or the target's hour angle is outside -6 h to +7 h |
| Tracking limit | Tracking stops by itself below 15 degrees or past hour angle +7 h |
| Hard limits and E-stops | Read every second. Two consecutive non-zero readings disable the drives and stop tracking |
| Loss of 24 V | Disables the drives |
| Hard fault | Stops tracking, slewing and dome auto. It stays set until the TCS process restarts |
| Offsets | Only while tracking in slow gear, at most 3600 arcsec per axis |
| Focus range | 20000 to 28000 |

### What the TCS leaves to its clients

| Gap | Consequence for a robot |
| --- | --- |
| No weather, rain or Sun check anywhere | Whoever commands the telescope must close it |
| No reaction to a client disconnecting, and none on TCS exit | If chimera dies with the dome open, it stays open |
| A refused slew still answers `ok:true`, and the reason is only in the TCS log | The driver must confirm that the slew started and ended at the target |
| `SHUTTER` always answers `ok:true` | The driver must read the limit switches |
| `STATUS` shows only the shutter's open limit. The closed limit is in the `SHUTTER` query | A shutter stuck halfway reads as "not open" in `STATUS` |
| `STATUS.HardLimits` is always 0 | Use the `LIMITS` command |
| A limit or E-stop trip does not latch. When the bits clear, the TCS initializes the drives again by itself | The supervisor has to hold its own lock until a person releases it |
| `LocalControl` is reported and never acted on | The dome PLC ignores motion in Local mode while the TCS answers `ok` |
| Any client can send any command, including `EXIT` and raw CAN writes, with no authentication | One program must own the telescope each night, by agreement |
| No park command and no hour-angle slew | Park, cover and flat positions are computed by the client |
| `DOME AUTO` can stall short of the target | The client must check that the dome follows |

### The CCD application

The Swope app listens on TCP port 51911 for `exptime`, `object`, `comment`, `imagetype`, `start`, `move_filter`, `get_wheels`, `status`, `version` and the focus commands. For unattended use it has four limitations:

- The server starts only when a person clicks Startup.
- `start` can open a modal dialog and wait for an answer.
- There is no abort command.
- The end of an exposure is a `status` value going back to 0. An error or the name of the file written is never reported.

The app writes four FITS files per exposure, one per amplifier, and keeps symbolic links `ccdc1.fits` to `ccdc4.fits` pointing at the newest frame. `SwopeCamera` reads those links and joins the quadrants, which is why chimera has to run on the same Mac as the app.

### What chimera-swope has

| Instrument | Works today | Needed for robotic use |
| --- | --- | --- |
| [`SwopeTelescope`](../../../chimera_swope/instruments/swopetelescope.py) | Slew, track, offsets, position, `min_altitude` check | Confirm that a slew started and arrived, with a timeout. `park()` powers the drives off and `unpark()` waits on a test with inverted meaning. No Sun check |
| [`SwopeDome`](../../../chimera_swope/instruments/swopedome.py) | Open and close shutter with a 600 s wait on the open limit, dome auto on and off | Read the closed limit. Raise when a close fails. `slew_to_az` and `is_slewing` are not implemented. No windscreen |
| [`SwopeCamera`](../../../chimera_swope/instruments/swopecamera.py) | Exposures and filters through the Swope app | Timeouts and errors where it now uses `assert`. Abort |
| [`SwopeFocuser`](../../../chimera_swope/instruments/swopefocuser.py) | Absolute moves in range | Nothing blocking |
| [`SwopeWeatherStation`](../../../chimera_swope/instruments/swopeweatherstation.py) | Temperature, humidity, wind, pressure, rain and DIMM seeing from env-api | It returns 0.0 for a missing value, and 0% humidity reads as safe. It must return NaN. One station only |
| [`SwopeFan`](../../../chimera_swope/instruments/swopefan.py), [`SwopeDomeLamp`](../../../chimera_swope/instruments/swopedomelamp.py) | Tube fans, dome lights | Nothing blocking |
| `SwopeGuider` | Empty | Decide first whether CCD imaging needs guiding |

The repository also has a TCS simulator in Docker, but it starts powered off and cannot power on or slew, so it cannot yet exercise a night.

## Proposed system

```mermaid
flowchart TB
    subgraph MAC["Swope instrument Mac"]
        subgraph CH["chimera, started by launchd"]
            SUP["Supervisor"]
            ROB["RobObs"]
            SCH["Scheduler"]
            CTL["Autofocus, PointVerify, sky flats"]
            INS["Swope instruments: telescope, dome, focuser, camera, fans"]
            WS["Weather stations 0, 1 and 2"]
        end
        APP["Swope CCD app, TCP 51911"]
    end
    TCS["Swope-TCS, TCP 50000"]
    ENV["env-api: swope, dupont and magellan stations"]
    WD["Watchdog on another host. It can only stop and close"]
    P(["Person on call"])
    HWD["Drives, dome PLC, focus"]
    CCD["CCD server"]
    ENV --> WS
    WS --> SUP
    SUP -->|"start and stop"| ROB
    ROB -->|"next program"| SCH
    SCH --> INS
    SUP -->|"open, close, park"| INS
    CTL --> INS
    INS --> TCS
    TCS --> HWD
    INS --> APP
    APP --> CCD
    SUP <--> P
    ENV --> WD
    SUP -. "heartbeat" .-> WD
    WD -->|"stop and close shutter"| TCS
    WD --> P
```

The design choices behind the diagram:

1. chimera runs on the Swope instrument Mac, because `SwopeCamera` reads the app's preferences and FITS files from local disk. It should start from a LaunchDaemon, as the Henrietta deployment already does (`deploy/launchd/`), so it survives reboots and logouts.
2. One chimera process holds everything at first, as at OPD. T80S ran the supervisor in its own process on its own host under the old chimera. Doing the same with chimera 0.2 would stop one hung driver call from freezing the supervisor, and it should be tried in simulation before any night depends on it.
3. One program commands the telescope per night. TPS and the Swope app's telescope window stay closed, or read-only, while chimera has the telescope. The TCS cannot enforce this, so the supervisor should check `SOCKET_STAT` for other clients and report them.
4. Three weather-station instances read the three site stations. The existing driver takes its URL from configuration, so this needs no new code beyond the NaN fix.
5. A watchdog runs somewhere other than the Mac. It is described under "A closer of last resort" below.
6. RobObs, the Scheduler and the calibration controllers are used as they are. Swope-specific code stays inside the instrument drivers.

A configuration sketch for the controllers, modeled on the OPD file:

```yaml
weatherstations:
  - {name: swope,    type: SwopeWeatherStation}
  - {name: dupont,   type: SwopeWeatherStation,
     swope_weather_host: "http://env-api.lco.cl/metrics/weather?source=dupont&start_ts="}
  - {name: magellan, type: SwopeWeatherStation,
     swope_weather_host: "http://env-api.lco.cl/metrics/weather?source=magellan&start_ts="}

controllers:
  - type: Scheduler
    name: swope_scheduler
  - type: RobObs
    name: robobs
    site: /Site/0
    schedulers: /Scheduler/swope_scheduler
    telescope: /SwopeTelescope/swope
    max_consecutive_errors: 3
  - type: Supervisor
    name: telops
    site: /Site/0
    telescope: /SwopeTelescope/swope
    dome: /SwopeDome/swope
    camera: /SwopeCamera/ccd
    scheduler: /Scheduler/swope_scheduler
    robobs: /RobObs/robobs
    weatherstations: /SwopeWeatherStation/swope,/SwopeWeatherStation/dupont,/SwopeWeatherStation/magellan
    checklist_dir: /Users/Shared/swope/checklist
    freq: 0.02            # one checklist cycle every 50 s
    max_weather_age: 10.0 # minutes
```

## Interlocks

Six layers protect the telescope. Each one assumes the layer above it can fail.

```mermaid
flowchart TB
    L6["6. People: E-stop buttons, key switch, operator lock by phone"]
    L5["5. RobObs: night only, airmass at start and end of a block, block ends before dawn"]
    L4["4. Supervisor: flags and lock keys, weather, time of day, stale data"]
    L3["3. chimera-swope drivers: altitude limit, timeouts, read-back after every command"]
    L2["2. TCS: altitude 15 degrees, hour angle -6 h to +7 h, platform down, drives initialized"]
    L1["1. Hardware: limit switches, E-stop chain, 24 V key, PLC Local mode, shutter timeout"]
    WD["Watchdog: stops and closes when layer 4 goes silent or the weather is bad"]
    L6 --> L5
    L5 --> L4
    L4 --> L3
    L3 --> L2
    L2 --> L1
    WD -.-> L2
```

Layers 1 and 2 exist and are not changed by this plan. Layers 4 and 5 exist in chimera and need Swope rules. Layer 3 and the watchdog are the new work.

### Hazards and who stops them

| Hazard | Stopped today by | In the robotic system | Still open |
| --- | --- | --- | --- |
| Telescope driven into a limit | TCS software limits, then the limit switches | Same, plus `min_altitude` in the driver and airmass limits in RobObs | Agree on one altitude limit: the manual says 20 degrees, the TCS enforces 15, the chimera configs use 23 and 30 |
| Rain on the mirror | The observer | Supervisor closes on the rain gauge. Watchdog closes if the supervisor is silent | The rain gauge is read through one web service |
| Wind and humidity | The observer | Supervisor closes on the limits and reopens after the hold time | Gust limit, dew limit |
| Sunlight on the mirror or detector | The observer | Supervisor opens only after sunset and closes before sunrise. A clock rule backs it up | A Sun-distance check in the telescope driver |
| Dome open and nobody watching | Cannot happen with an observer present | Watchdog | Depends on the watchdog being built |
| A person on the platform or in the dome | The platform sensor blocks slews, and the person holds the E-stop | Supervisor locks while `Platformdown` is false or `LocalControl` is set, and opens only after a person confirms the dome is empty | The TCS still accepts jogs, offsets and tracking with the platform up |
| Slewing with the mirror cover on | The observer | A `cover` key that only a person releases | No sensor reports the cover state. A test exposure with the dome lights on could check it, as OPD does |
| Two programs commanding at once | Convention | One commander per night, with a client check | Needs TCS support to enforce |
| Shutter stuck part way | The observer looks | Driver reads both limit switches and raises an alarm | Nothing can force it closed |
| TCS hard fault | Restart of the TCS by hand | Supervisor locks and calls a person | No command clears the fault |
| Power loss | Unknown | Unknown | Ask what the shutter and the PLC do on mains loss, and what is on a UPS |

### Proposed lock keys for Swope

| Key | Locks | Set when | Released when |
| --- | --- | --- | --- |
| `sunup` | dome | morning twilight begins | evening window opens |
| `cover` | dome | every morning close | a person confirms the cover is off, the platform is down and the dome is empty |
| `wind` | dome | average wind above 35 mph | below 30 mph for 5 min, or below 35 mph for 30 min |
| `humidity` | dome | humidity above 80% | below 80% for 30 min |
| `dew` | dome | dew gap below 2 °C (to be agreed) | above 5 °C for 30 min |
| `rain` | site | any rain | dry for 30 min |
| `weather_stale` | dome | no station has fresh data | any station is fresh again |
| `tcs` | dome | TCS unreachable, hard fault, a limit or E-stop bit, drives not initialized | a person, after looking |
| `local` | dome | `LocalControl` set or platform not down | both clear and a person confirms |
| `operator` | dome | a person sends `/lock` | the same way |

The `tcs` and `local` keys need a new condition in chimera-supervisor that reads instrument health. The existing `telescope` condition knows only parked, cover, slewing and tracking states.

### May the dome open?

```mermaid
flowchart TD
    A(["Open requested by a rule or a person"]) --> B{"Site flag ready or operating?"}
    B -- no --> X(["Refuse, and report which key holds"])
    B -- yes --> C{"Dome flag ready or operating?"}
    C -- no --> X
    C -- yes --> D{"TCS healthy: drives initialized, remote mode, platform down, no limit or E-stop bit?"}
    D -- no --> X
    D -- yes --> E{"Sun below the horizon?"}
    E -- no --> X
    E -- yes --> F["Send SHUTTER OPEN"]
    F --> G{"Open limit read back within 35 s?"}
    G -- yes --> H(["Open. Dome flag operating"])
    G -- no --> I["Send SHUTTER CLOSE, set the dome flag to error, call a person"]
```

The first two checks exist in the supervisor. The others belong in `SwopeDome.open_slit()`, so that they also apply when a person opens the dome from the command line.

## Weather station redundancy

### How chimera chooses a reading

The supervisor is given an ordered list of weather stations. When a condition needs a quantity, it asks the stations in order and takes the first one that has fresh data and returns a number. Fresh means younger than `max_weather_age` (10 minutes by default), judged by the reading's own timestamp against the site clock. A station that returns NaN is saying "I do not measure this", and the next one is asked. This is how OPD takes humidity from one station and transparency from another.

```mermaid
flowchart TD
    Q(["A condition needs a quantity, for example wind speed"]) --> S0{"Station 0 fresh, with a number?"}
    S0 -- yes --> V0["Use station 0"]
    S0 -- no --> S1{"Station 1 fresh, with a number?"}
    S1 -- yes --> V1["Use station 1"]
    S1 -- no --> S2{"Station 2 fresh, with a number?"}
    S2 -- yes --> V2["Use station 2"]
    S2 -- no --> N["No fresh value anywhere"]
    N --> T1["A plain threshold passes, so a close rule fires"]
    N --> T2["A threshold with for: fails, so nothing reopens"]
```

With no fresh value from any station the supervisor assumes the worst in both directions. A plain threshold such as `wind_speed above: 16` counts as true, so close rules fire. A threshold with a hold time, such as `wind_speed below: 13 for: 1h`, counts as false, so nothing reopens on old data. The `rain` condition follows the same rule: with no answer, `raining` is true and `dry` is false. Hold timers are stored on disk, restart on every bad sample and survive a chimera restart.

Two rules for writing checklists follow from this.

- Every unlock rule needs a `for:`. A plain `below:` threshold passes on stale data and would release a lock while blind.
- A `for:` condition goes first in its item. The timer only advances on cycles that reach it, so behind another condition it can go stale and fire late.

### T80S and OPD

T80S listed three stations from three owners: its own mast, the LCOGT station and the Blanco 4 m station. The thesis states the intent directly: "in the event of an environment instrument failure the next on the priority list is used". The stations differed in what they measured, and the Blanco station was the one with seeing.

OPD has two stations that complement each other. Station 0 gives humidity and wind. Station 1 is a cloud sensor that gives transparency and rain, and its humidity and wind values are switched off because the data file carries constants in those fields. OPD therefore has no backup for humidity and wind. When station 0 goes stale the dome closes and takes the `weather_stale` key until data returns.

### Proposal for Swope

The site weather service (env-api) serves three stations: `swope`, `dupont` and `magellan`. Each reports temperature, humidity, pressure, wind (minimum, average and maximum), wind direction and rain intensity. The Swope station sends a record about every 66 seconds. The order should be Swope first, then du Pont, then Magellan, by distance.

| Quantity | Close | Reopen | Source of the number |
| --- | --- | --- | --- |
| Average wind | above 35 mph (15.6 m/s) | below 30 mph (13.4 m/s), or below 35 mph for 30 consecutive minutes | LCO "Weather Restrictions" (MATOP, 2015) |
| Humidity | above 80% | below 80% for 30 consecutive minutes | Same |
| Rain | any | dry for 30 min | OPD practice. LCO has no written number |
| Dew gap | below 2 °C | above 5 °C for 30 min | Placeholder from the Swope app's advisory tab. To be agreed |
| Gusts | 45 mph | to be agreed | Placeholder from the Swope app's advisory tab. LCO has no written gust rule |
| Low, dark, threatening clouds | operator's judgment in the LCO text | | No sensor |
| Lightning | emergency shutdown by staff | | Stays a human procedure |
| Dust | "TBD" in the LCO text | | Dust sensors exist only at Magellan |

The wind and stale-data rules as a checklist, with the stations numbered 0 (Swope), 1 (du Pont) and 2 (Magellan). This fragment passes `chimera-supervisor validate`. It has not run against real data.

```yaml
checklist:

  weather_all_stale:
    description: No station has fresh data -> close and lock (key weather_stale)
    conditions:
      - {condition: weather_station, station: 0, state: stale}
      - {condition: weather_station, station: 1, state: stale}
      - {condition: weather_station, station: 2, state: stale}
      - {condition: flag, instrument: dome, not_locked_with_key: weather_stale}
    responses:
      - {action: dome, do: close_slit}
      - {action: stop_all}
      - {action: lock, instrument: dome, key: weather_stale}
      - {action: notify, message: "Swope: no weather data from any station. Closed and locked."}

  # "Any station is back" is an OR, so it takes one item per station.
  # The items for stations 1 and 2 are identical apart from the index.
  weather_recovered_swope:
    description: Swope station back -> release the weather_stale key
    conditions:
      - {condition: weather_station, station: 0, state: ok}
      - {condition: flag, instrument: dome, locked_with_key: weather_stale}
    responses:
      - {action: unlock, instrument: dome, key: weather_stale}
      - {action: set_flag, instrument: dome, flag: ready}

  close_on_wind:
    description: Average wind above 35 mph (15.6 m/s) -> close and lock (key wind)
    conditions:
      # A total dropout locks only through weather_stale, which is earlier
      # in this file. Without this line it would also take the slower wind key.
      - {condition: flag, instrument: dome, not_locked_with_key: weather_stale}
      - {condition: wind_speed, above: 15.6}
      - {condition: flag, instrument: dome, not_locked_with_key: wind}
    responses:
      - {action: dome, do: close_slit}
      - {action: stop_all}
      - {action: lock, instrument: dome, key: wind}
      - {action: notify, message: "Swope: closed on wind."}

  unlock_wind_below_30mph:
    description: Wind below 30 mph (13.4 m/s) for 5 minutes -> release the wind key
    run: always
    conditions:
      - {condition: wind_speed, below: 13.4, for: 5m}
      - {condition: flag, instrument: dome, locked_with_key: wind}
    responses:
      - {action: unlock, instrument: dome, key: wind}
      - {action: set_flag, instrument: dome, flag: ready}

  unlock_wind_below_35mph:
    description: Wind below 35 mph (15.6 m/s) for 30 minutes -> release the wind key
    run: always
    conditions:
      - {condition: wind_speed, below: 15.6, for: 30m}
      - {condition: flag, instrument: dome, locked_with_key: wind}
    responses:
      - {action: unlock, instrument: dome, key: wind}
      - {action: set_flag, instrument: dome, flag: ready}
```

The opening side, for the period in which a person still handles the cover:

```yaml
checklist:

  confirm_cover_off:
    description: A person confirms the cover is off, the platform is down and the dome is empty
    responses:
      - {action: unlock, instrument: dome, key: cover}
      - {action: set_flag, instrument: dome, flag: ready}
      - {action: notify, message: "Swope: cover confirmed off. The dome may open after sunset."}

  unlock_at_sunset:
    description: Evening -> release the sunup key (opens nothing)
    run: always
    conditions:
      - {condition: time, after: sunset}
      - {condition: time, before: sunset, offset: +6h}
      - {condition: flag, instrument: dome, locked_with_key: sunup}
    responses:
      - {action: unlock, instrument: dome, key: sunup}
      - {action: set_flag, instrument: dome, flag: ready}

  open_after_sunset:
    description: Open once every key is released, then hand the night to robobs
    run: always
    on_error: abort
    conditions:
      - {condition: time, after: sunset}
      - {condition: time, before: sunrise_twilight_begin}
      - {condition: dome, slit: closed}
      - {condition: flag, instrument: site, is: ready}
      - {condition: flag, instrument: dome, is_not: lock}
      - {condition: flag, instrument: scheduler, is_not: operating}
    responses:
      - {action: telescope, do: unpark}
      - {action: dome, do: open_slit}
      - {action: dome, do: track}
      - {action: fan, do: switch_on, fan: /SwopeFan/tube}
      - {action: robobs, do: start}

  close_at_morning_twilight:
    description: Morning -> stop, close, park, and lock with sunup and cover
    conditions:
      - {condition: time, after: sunrise_twilight_begin}
      - {condition: time, before: "16:00"}   # UT, about midday at Las Campanas
      - {condition: flag, instrument: dome, not_locked_with_key: sunup}
    responses:
      - {action: stop_all}
      - {action: dome, do: close_slit}
      - {action: lock, instrument: dome, key: sunup}
      - {action: lock, instrument: dome, key: cover}
      - {action: dome, do: stand}
      - {action: telescope, do: park}
      - {action: fan, do: switch_off, fan: /SwopeFan/tube}
      - {action: notify, message: "Swope: closed for the day."}
```

Because `open_after_sunset` runs on every cycle, it is also the rule that reopens the dome after a weather key is released during the night. The dome leaves `lock` only when both `sunup` and `cover` are released, so the person's part is one message each afternoon, `/run confirm_cover_off`. If nobody sends it, the dome stays shut.

### Where the redundancy is thin

- All three stations arrive through one web service. If env-api or the network path to it fails, all three go stale together and the dome closes. This fails safe and costs observing time. A sensor at Swope that chimera reads directly would be a second path.
- The current driver returns 0.0 when a field is missing. Zero humidity and zero wind look perfect to every rule. The driver must return NaN and must compute its own dew point, since the service's `/latest` endpoint uses a mistyped constant and reads up to 1.8 °C low.
- "First fresh station wins" means the Swope station decides while it is alive. On 2021-02-16 the observers closed "because both Magellan and du Pont were reporting strong winds, although Swope weather station did not". A rule that closes when any fresh station is over the limit, and reopens only when all of them agree, would reproduce that judgment. It would also close Swope for wind on the Magellan ridge that never reaches it. This needs a decision from LCO operations and a new option in the supervisor.
- There is no cloud number. The Meteoblue forecast and the all-sky camera images in env-api could feed an advisory, and neither is a measurement of the sky over Swope now.
- The chimera weather interface has no gust method, and the supervisor has no gust condition.
- The supervisor never calls the cloud sensor's own "safe to open" output, at OPD or anywhere else. A sensor with a built-in safety decision is ignored unless a rule reads the underlying quantity.

## Keeping the telescope safe

### Working rules

1. Closing is always allowed. Opening needs every flag. No rule, script or person can open past a lock without releasing its key first.
2. Unknown means closed. Stale data, NaN, a station that does not answer and a TCS that does not answer are all treated as bad weather.
3. A command has succeeded when the state says so. The TCS replies `ok:true` to a shutter command that never reached the PLC and to a slew it then refuses, so every driver method reads the state back and has a timeout.
4. The shutter closes first. In a close-down list `close_slit` comes before `stop_all`, because stopping a running program can take minutes.
5. The dome driver retries everything except a failed close. A failed rotation should never kill an exposure. A shutter that will not close must raise an error and call a person.
6. Every reopening has a hold time, and each key is released only by the rule that owns it.
7. A person at the telescope has priority. Local mode, a raised platform and any E-stop bit lock the dome, and a person must release that lock.
8. One program commands the telescope per night.
9. Something outside chimera must be able to close the dome.
10. Every automatic action is reported to a person, with a photo when there is a camera.

### Failure modes

| Failure | How it is noticed | Response | Gap |
| --- | --- | --- | --- |
| Weather service down | All stations stale after 10 min | Close, lock `weather_stale` | None for safety. Lost time |
| chimera process dies | launchd restarts it. The watchdog sees no heartbeat | Watchdog closes after a few minutes | Watchdog not built |
| Mac loses power or network | Watchdog sees no heartbeat | Watchdog closes | Watchdog not built |
| TCS process dies | Driver calls fail | Lock `tcs`, call a person | Nothing can close the dome while the TCS is down. Needs a PLC-level close |
| TCS hard fault | `STATUS.HardFault` | Lock `tcs`, call a person | Dome auto has stopped. The shutter can still be closed |
| Shutter does not confirm closed | Closed-limit bit not set after the timeout | Retry, then alarm | A person must go to the dome |
| Dome stops following | `Dome_is_in_sync_with_tel` false for too long | Send the dome command again, pause exposures | The comparison in the TCS does not wrap at 0/360 |
| One driver call hangs | Other calls stop answering | Watchdog, as for a dead process | chimera issue 31 |
| Scheduler does not stop | Exposures continue after `stop_all` | The dome is already closed, so data are lost and the telescope is safe | chimera issue 19 |
| Slew refused silently | `Slewing` never becomes true | Driver raises, RobObs counts an error | None once the driver checks |
| CCD app waiting on a dialog | Exposure never ends | Timeout, then program ERROR | Needs the app change |
| Pointing lost | Plate solve fails or is far off | Re-solve and `CSET`, or stop after repeated errors | Needs chimera-pverify at Swope |
| Earthquake, fire, lightning | People | Operator lock | Stays a human procedure |

### A closer of last resort

At OPD the telescope computer left the network for a night and nothing was watching the weather. A crashed helper program cost another night without a single notification. Swope needs a closer that does not depend on the chimera computer. There are three places to put one, and they protect against different failures.

| Where | How it works | Survives | Who builds it |
| --- | --- | --- | --- |
| A small program on another host | It reads env-api and the TCS `STATUS` and listens for a heartbeat from the supervisor. If the shutter is open and the weather is over a limit, the Sun is up or the heartbeat has stopped, it sends `STOP` and `SHUTTER CLOSE` and calls a person. It has no command that opens anything | Loss of chimera or of the Mac | This project |
| Inside the TCS | A client arms a robotic mode and sends a heartbeat. When the heartbeat stops, the TCS closes the shutter itself | The above, plus loss of the network between the Mac and the TCS | TCS maintainer |
| In the dome PLC | A rain sensor or a "mains lost" contact wired to the PLC closes the shutter | Everything except the PLC itself | LCO electronics |

The first option can be written and tested now and should exist before the first night without a person in the control room. The other two are requests to make during phase 0.

### The Sun

Nothing in the TCS, TPS or the Swope app checks the Sun. In this plan the supervisor opens after sunset and closes at the start of morning twilight, a clock rule closes again at a fixed time in case the first rule failed, and the watchdog closes if the shutter is open with the Sun up. T80S opened two hours before sunset with the dome turned away from the Sun to cool the optics. Swope can adopt that once the closing side has a season of clean record. The telescope driver should also refuse any target within a set distance of the Sun while it is above the horizon.

### People in the dome

The platform sensor blocks slews in the TCS but not jogs, offsets or tracking. The dome PLC ignores remote motion in Local mode, and the TCS reports success anyway. A robot must therefore read both signals and lock on them. The daily cover handling is also the moment someone is closest to the telescope, which is why the plan ties the evening opening to a person's explicit confirmation. A maintenance lockout that the TCS enforces for every client is the proper fix and is on the list of requests.

## Ideas not built yet or not written down

These came from the development session history, the OPD issue list, the Swope app's telescope plan and the analysis for this document. The session-history search ran on keywords only, because its semantic index was 28% built, so this list may be incomplete.

### From the OPD work

| Idea | Status |
| --- | --- |
| A watchdog for the host and for helper programs, with core dumps kept | Open (issue 62). No dead-man mechanism exists anywhere in chimera |
| Server-side timeouts on the bus, so one hung call cannot block the rest | Open (issue 31) |
| Dropping dead sockets with a bus ping | Open (issue 25) |
| A stop that reliably ends a running program between frames | Open (issue 19) |
| Closing after 30 min of continuous cloud | Written, switched off in production |
| Alerts when the queue is stuck or a flag is stranded, and a night-status page | Planned (issue 88, `STATUS_UI_PLAN.md`) |
| The dome was 20 degrees off the telescope through an occultation, and nothing noticed | Open, high priority (issue 87) |
| Holding exposures during a pier flip | Open (issue 76). Swope's mount does not flip |
| Alternate programs chosen by length, ignoring priority | Open (RobObs issue 79) |
| Age limit on a program kept across a stop | Open (issue 83) |
| Production running on unmerged pull requests | Open (issue 74). Swope should pin released versions |
| Autofocus without tests, and a fake autofocuser for the simulator | Open (issues 73 and 45) |
| Reading the slit state from the dome hardware | A FIXME in the OPD dome driver. Never listed as an issue |
| Using the cloud sensor's own "safe to open" output | Never discussed. Found by reading the code |

### From the Swope app's telescope plan

| Idea | Status |
| --- | --- |
| Guided start-of-night and end-of-night checklists (G8) | Not built. The supervisor's procedures cover the same ground |
| Windscreen follows the telescope altitude (G9) | Not built. chimera has a `DomeWindScreen` interface that `SwopeDome` does not implement |
| One-button weather close-up: stop, close, windscreen up, park, dome to 180 (G10) | Not built. It is the supervisor's close-down list |
| Dome-follow monitor (G11) | Not built. Needed in `SwopeDome` |
| All-sky image in the app (G12) | Not built |
| Dome PLC alarms (G13) | Needs the TCS to publish the PLC fault bits |
| Maintenance lockout (G14) | Needs TCS support |
| Connected-clients display and a "target changed by someone else" flag (A9) | Not built. The supervisor needs the same check |
| Tracking-health alarm (B15) | Not built |
| Twilight-flat pointing helper (D14) | Not built. chimera-skyflat does this |
| Plate-solve pointing recovery (D21) and guided CSET (E11) | Not built. chimera-pverify is the starting point |
| Weather advisory limits, the reopen hold, fallback stations and a 30-minute mean | Limits exist as placeholders. The rest is not built, and the advisory never acts |
| Automatic M1 cover (STI-973) | In mechanical design since November 2025. It will need open, close and status in the TCS |

### New in this plan

| Idea | Where it would go |
| --- | --- |
| "Close if any fresh station is over the limit, reopen when all agree" as an option per condition | chimera-supervisor |
| A condition that is true while at least one station is fresh, replacing the item-per-station pattern | chimera-supervisor |
| A gust quantity and condition | chimera weather interface and chimera-supervisor |
| A Sun-altitude condition, in place of clock offsets from sunset | chimera-supervisor |
| A condition on instrument health (TCS reachable, no hard fault, remote mode, platform down) | chimera-supervisor and `SwopeTelescope` |
| A shadow mode in which every response is replaced by a notification | chimera-supervisor, or a notify-only copy of the checklist |
| A heartbeat event from the supervisor for the watchdog | chimera-supervisor |
| A `cover` key released by a person's daily confirmation | Swope checklist |
| A test exposure with the dome lights on to check that the cover is off, as OPD does with its lamp | Swope checklist and a small script |
| Replaying a year of site weather through the checklist and comparing with the night reports | Test tooling |

## Work plan

### Phase 0: agree on the rules

This phase needs no code. Decide the weather limits, the altitude limit, who handles the cover and when, whether the console stays powered between nights, the notification channel, and which nights the tests may use. Send the TCS and Swope app requests listed under "Open questions".

Done when the limits table is signed off by LCO operations and each request has an owner.

### Phase 1: drivers that report the truth

- Weather: NaN for missing values, own dew point, three station instances, tests with canned replies.
- Telescope: confirm slew start and arrival with timeouts, a real `park()` and `unpark()`, health readings (`LIMITS`, `HardFault`, `LocalControl`, `Platformdown`), a Sun check, and the `NEXTOBJ` field names the server expects.
- Dome: read both shutter limits, raise on a failed close and retry everything else, `slew_to_az`, `is_slewing`, a dome-follow check, the windscreen.
- Camera: timeouts and errors in place of `assert`, and the Swope app changes (server starts by itself, no dialogs under remote control, abort, error and file name in the reply).
- Simulator: a TCS simulator that can power on, slew, and inject faults.

Done when every driver method has been exercised against the simulator with injected faults, and once at the telescope on an engineering night with a person at the console.

### Phase 2: simulated nights

Run the full stack (supervisor, RobObs, scheduler, Swope checklists) against fake instruments. OPD has two setups to copy: a fast-forward configuration that speeds the clock up 120 times for RobObs and the scheduler, and a simulated twin in Docker that runs the supervisor and its checklist against fake devices and the real weather stations. The Swope time rules need the supervisor under the sped-up clock, which the OPD fast-forward setup leaves out, so that they can be run through a full year of dates at the latitude of Las Campanas. Replay a year of recorded site weather through the weather rules.

Done when a simulated year contains no opening in daylight and no missed close, and the differences between the replay and the observers' recorded closures are understood.

### Phase 3: shadow mode at the telescope

The supervisor runs on real weather and real telescope status with every response replaced by a message ("would close now: wind"). Observers work as usual.

Done after 20 nights in which every closure by an observer has a matching message, and every "would open" during a closed period has an explanation.

### Phase 4: supervised queue nights

An observer is present. The supervisor may close, lock and reopen. RobObs and the scheduler take the data. The observer handles the cover, confirms it each evening and watches.

Done after 10 nights with every automatic close confirmed by the limit switch, and with measured numbers for time lost to faults.

### Phase 5: remote-attended nights

Nobody is in the control room. The day crew handles the cover. One person is on call. The first watchdog is running on another host.

Done after a full season without an unsafe event, with every fault that needed a visit to the dome recorded.

### Phase 6: unattended

This phase waits for the automatic mirror cover, a close that survives the loss of the chimera computer and of the network (TCS or PLC level), a cloud measurement, and a way to recover from a TCS hard fault without a visit.

## Open questions

For LCO operations and the telescope scientist:

- Which altitude limit applies to robotic slews: 15, 20 or something higher?
- May the key switch and console power stay on between nights?
- Who removes and replaces the mirror cover, and at what times?
- Are the 2015 wind and humidity limits right for a telescope with nobody present? What are the gust and dew limits?
- Should strong wind at du Pont or Magellan close Swope when its own station reads low?
- What does the shutter do when mains power is lost, and which of the PLC, TCS, network and Mac are on a UPS?
- Is Telegram acceptable from the instrument network, or should notifications go to Slack?
- What inspection is required after an earthquake before a robot may move the telescope again?

For the TCS maintainer:

- A heartbeat that closes the shutter when the commanding client goes silent.
- The reason for a refused slew in the reply, and an honest reply from `SHUTTER`.
- The hard limits and the shutter's closed limit in `STATUS`.
- A command that clears a hard fault, and a park command.
- A way for one client to own the telescope, and protection for `EXIT` and the engineering commands.
- A fix for `DOME AUTO` stalling short of the target.
- The 1.2.1 source, so the driver is written against what runs.

For the Swope app:

- Start the TCP server without a click, or move chimera to the planned WebSocket service.
- No modal dialogs for remote commands, an abort command, and the result and file name of each exposure.

For chimera:

- Does the supervisor in its own process work on the 0.2 bus, and does it survive a hung driver in the other process?
- Which of the new supervisor conditions listed above should exist before phase 3?

For the science users:

- Which programs go first: supernova follow-up, standard fields, something else?
- Do those exposures need the guider?
- Are twilight flats enough, or does a switched dome lamp have to be part of phase 1?
- Should focus come from the Swope app's model, from chimera's autofocus, or from both?

## Sources

- W. Schoenell, "Multi-band galaxy surveys", PhD thesis, Universidad de Granada, 2017. Chapter 2 (T80S), sections 2.4 (weather and limits), 2.6 (chimera), 2.7 (plugins), Fig. 2.4 and Appendix D. The thesis does not cover OPD.
- Silva, Schoenell, Ribeiro and Kanaan 2017, chimera v1.0, the reference the thesis gives for chimera.
- chimera 0.2 source and `docs/chimerafordevs.rst`, [astroufsc/chimera](https://github.com/astroufsc/chimera).
- chimera-supervisor 2.0: `README.rst`, `docs/DESIGN.md`, `docs/configuration.rst`, `docs/examples/t80s/`.
- chimera-robobs: `README.md` and the controller source.
- T80S: `chimera/t80/chimera.config/` and the legacy rules in `t80s_scripts/supervisor/`.
- OPD: the `lna40` repository (`chimera.production.config`, `checklist/`, `systemd/chimera.service`, `docs/PENDING_ISSUES.md`) and `chimera-lna`.
- Swope TCS source (`Swope-TCS` 1.2.0) and TPS source (`TPS-Swope`).
- Swope app source and `docs/plans/telescope_control.md` in the `swope` repository.
- This repository: [`chimera_swope/instruments/`](../../../chimera_swope/instruments/), [`etc/chimera_ccd.config`](../../../etc/chimera_ccd.config), [`deploy/launchd/`](../../../deploy/launchd/), [`simulator/swope/`](../../../simulator/swope/).
- LCO archive: "Weather Restrictions" (MATOP, version 6, 2015-10-25); STI-973, automatic M1 cover; Swope night report of 2021-02-16.
- Development session history from July to November 2026, searched by keyword.
