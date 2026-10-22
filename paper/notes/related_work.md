# Verified related-work register

Research/access date: **23 October 2026**. This is a focused literature search, not a systematic Scopus/IEEE/CNKI review. Every bibliography entry below has a primary publisher, author, manufacturer, or project source opened or explicitly attempted. Direct MDPI/PMC browser requests returned 403/429 or CAPTCHA; the complete publisher-deposited XML for the three target papers was successfully retrieved from Europe PMC and read locally. Publisher-deposited Crossref metadata verifies identifiers and bibliographic fields for older Elsevier papers. An inaccessible publisher page is never described as full text read.

Local evidence is in `literature/`: complete XML/text for the three target papers; selected PDFs, extracted text, code/API snapshots; Crossref JSON; `retrieval_manifest.json` with HTTP status and SHA-256 for downloaded sources. The bibliography is deliberately selective (15 entries). Not all entries need to be cited in the manuscript.

## Interpretation boundaries for the manuscript

- IMU ovenization, PID/PWM heating, and thermal isolation are established. This work cannot claim their invention.
- Din's object is a **commercial BMI088 repackaged** on a gold thin-film heater and glass isolation platform, including vacuum-packaged and non-vacuum-packaged devices. Do not describe it as an unrelated custom gyroscope or only a simulation.
- Xia uses a TEC that can heat and cool a gyroscope casing, and combines model compensation with temperature regulation. Its reported startup time is not directly comparable with a resistive PCB island's first arrival at its setpoint.
- Chen includes physical device characterization and plant identification, but its controller comparisons are **simulation results**. This one paper does not establish that all or most MEMS fuzzy temperature studies are simulation-only.
- Furnace HAC/fuzzy comparisons already exist. The focused search does not prove that this is the first HAC temperature controller or the first controller comparison for IMU heaters.
- The opened PX4 implementation uses `(V_nom/V)^2` **when supply voltage exceeds nominal**, after PI/feed-forward time-on calculation and clipping; it also disables heating for stale battery data when compensation is configured. It establishes prior art for the power-normalization principle, not identity of every implementation detail.
- API/manual/code examples establish practical use, not a quantitative published comparison or adoption prevalence. Avoid “widely used” unless separately supported.
- MCU computation-time benefits remain to be measured. None of these sources proves the current implementation faster than Sugeno interpolation or proves a DWT-cycle advantage on STM32H7.

## Citation records

### din2023

**Citation:** Hussamud Din, Faisal Iqbal, Jiwon Park, Byeungleul Lee. “Bias-Repeatability Analysis of Vacuum-Packaged 3-Axis MEMS Gyroscope Using Oven-Controlled System.” *Sensors* **23**(1), 256 (2023). DOI [10.3390/s23010256](https://doi.org/10.3390/s23010256).

**Primary URLs:** [publisher](https://www.mdpi.com/1424-8220/23/1/256); [complete publisher XML through Europe PMC](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9824465/fullTextXML).

**Access:** **Full text read**, XML sections 1–5 and experiment descriptions; stored as `literature/PMC9824465.xml` and `.txt`. MDPI and PMC HTML open attempts were blocked. Issue date is 2023; electronic publication date in XML is 26 December 2022. Use 2023 for the issue citation.

**What it did:** Integrated an Au thin-film microheater beneath a Bosch BMI088, mounted on a micromachined glass isolation platform in an LCC package. LabVIEW PID/PWM and NI8452 interface regulate temperature. Tested three vacuum and three non-vacuum devices, including turn-on repeatability under ambient conditions and at a controlled temperature. Section 3.2 reports a 50 s bias warm-up analysis; the repeatability experiment uses alternating 30 min ON/OFF intervals. Section 4 compares packaging conditions.

**Relevance/limits:** Direct IMU heater precedent and motivation for gyro-bias validation. Its bias-repeatability improvements are about combined packaging/ovenization, not HAC versus optimized PI. The 50 s value is bias warm-up from that experiment, not a universally defined heater settling metric. Do not compare it numerically with our boost arrival time without matching definitions.

### xia2009

**Citation:** Dunzhu Xia, Shuling Chen, Shourong Wang, Hongsheng Li. “Microgyroscope Temperature Effects and Compensation-Control Methods.” *Sensors* **9**(10), 8349–8376 (2009). DOI [10.3390/s91008349](https://doi.org/10.3390/s91008349).

**Primary URLs:** [publisher](https://www.mdpi.com/1424-8220/9/10/8349); [complete XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3292111/fullTextXML).

**Access:** **Full text read**, especially sections 4–7; XML/text stored locally. Published 21 October 2009. The deposited XML title omits the initial “Microgyroscope”; the bibliography follows the full printed publisher title, also shown in the publisher's indexed citation exports at [article notes](https://www.mdpi.com/1424-8220/9/10/8349/notes) and [official PDF](https://www.mdpi.com/1424-8220/9/10/8349/pdf?version=1403311829). Direct browser opens of these publisher routes were blocked; the complete XML is the full-text access route. This is **not a 2010 paper**.

**What it did:** Characterized microgyroscope temperature dependence; compared BP neural-network and polynomial models, implementing polynomial compensation for real-time simplicity. Built a casing-level closed loop using DS18B20 sensing, an OPA548-driven TEC, and integral-separated incremental PID. Section 6 describes heat/cool operation and a 2 s sampling interval. Section 6.2 reports approximately 900 s to stable temperature and a maximum absolute casing-temperature error within 0.3 C over the stated ambient range.

**Relevance/limits:** Shows that temperature control and output compensation can complement each other. Supports temperature-dependent gyro error and existing PID/TEC regulation. It does not support a claim that thermal control always removes bias or that its startup/precision is inferior under an equivalent experiment.

### chen2021

**Citation:** Jiaxiao Chen, Qianbo Lu, Jian Bai, Xiang Xu, Yuan Yao, Weidong Fang. “A Temperature Control Method for Microaccelerometer Chips Based on Genetic Algorithm and Fuzzy PID Control.” *Micromachines* **12**(12), 1511 (2021). DOI [10.3390/mi12121511](https://doi.org/10.3390/mi12121511).

**Primary URLs:** [publisher](https://www.mdpi.com/2072-666X/12/12/1511); [complete XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC8703788/fullTextXML).

**Access:** **Full text read**, sections 2–5; stored locally. Publication date 4 December 2021 verified from XML.

**What it did:** Used a three-layer microaccelerometer with platinum measuring/heating resistors. Performed resistor calibration and step-response identification. Combined GA selection of PID gains with online fuzzy gain adjustment based on error and error change. Evaluated response and disturbances in simulation.

**Relevance/limits:** Closest verified fuzzy-PID MEMS thermal-control reference. Distinguish physical plant identification from closed-loop hardware comparison: its reported controller-performance improvements are simulated. Its comparison does not demonstrate identical optimization budgets for all controller classes; do not import its claimed precision as a hardware guarantee.

### howechler1990

**Citation:** Nguyen Cat Ho and Wolfgang Wechler. “Hedge Algebras: An Algebraic Approach to Structure of Sets of Linguistic Truth Values.” *Fuzzy Sets and Systems* **35**(3), 281–293 (1990). DOI [10.1016/0165-0114(90)90002-N](https://doi.org/10.1016/0165-0114(90)90002-N).

**Primary URLs:** [publisher](https://www.sciencedirect.com/science/article/pii/016501149090002N); [publisher-deposited metadata](https://api.crossref.org/works/10.1016%2F0165-0114(90)90002-N).

**Access:** **Abstract only**, available in the publisher's indexed record; publisher open requests returned 403. Metadata independently retrieved from Crossref and stored as `literature/10.1016_0165-0114(90)90002-N.json`. Full text not read. Author spelling follows the publisher's displayed name; Vietnamese name parsing varies between databases.

**What it did:** Introduced an axiomatic algebraic description of linguistic truth values and hedge operations, examining properties that preserve semantic structure.

**Relevance/limits:** Foundational attribution for HA. Suitable for a high-level statement about algebraic linguistic domains. It does not verify our particular recursion, knot construction, interpolation equations, or stability.

### holanviet2008

**Citation:** Nguyen Cat Ho, Vu Nhu Lan, Le Xuan Viet. “Optimal Hedge-Algebras-Based Controller: Design and Application.” *Fuzzy Sets and Systems* **159**(8), 968–989 (2008). DOI [10.1016/j.fss.2007.11.001](https://doi.org/10.1016/j.fss.2007.11.001).

**Primary URLs:** [publisher](https://www.sciencedirect.com/science/article/abs/pii/S0165011407005040); [deposited metadata](https://api.crossref.org/works/10.1016%2Fj.fss.2007.11.001).

**Access:** **Abstract only** from the indexed publisher record; full publisher access returned 403. Crossref metadata retrieved and stored locally. Author given/family boundaries in Crossref are inconsistent; the bibliography preserves the full names without inventing expansions.

**What it did:** Developed HAC using semantically quantifying mappings instead of fuzzy-set membership semantics, and formulated tuning in terms of fuzziness measures and weighted averaging.

**Relevance/limits:** Prior optimization/design of HAC; prevents presenting parameter optimization as new. Does not establish the exact algorithm or computational performance of the present firmware.

### anh2013

**Citation:** N. D. Anh, Hai-Le Bui, Nhu-Lan Vu, Duc-Trung Tran. “Application of Hedge Algebra-Based Fuzzy Controller to Active Control of a Structure against Earthquake.” *Structural Control and Health Monitoring* **20**(4), 483–495 (2013). DOI [10.1002/stc.508](https://doi.org/10.1002/stc.508).

**Primary URL:** [publisher abstract](https://onlinelibrary.wiley.com/doi/abs/10.1002/stc.508).

**Access:** **Abstract only** in the indexed publisher record; direct attempts returned 403. Publisher metadata verifies authors, journal, volume, pages, issue-year 2013; early online date was 23 December 2011. Initials for the first author are intentionally retained as displayed by the publisher.

**What it did:** Described HA-based fuzzy control using SQMs and numerical simulation of an earthquake-excited ten-floor building with two actuators.

**Relevance/limits:** Established engineering application involving Bui/Lan and interpretable semantic quantification. It is a structural simulation, not IMU heater hardware or MCU timing evidence.

### duylan2010

**Citation:** Nguyen Tien Duy and Vu Nhu Lan. “Perfomace Comparison between Fuzzy Logic Controllers and Hedge Algebras-Based Controller for Furnace.” *Vietnam Journal of Science and Technology* **48**(2) (2010). DOI [10.15625/0866-708X/48/2/1132](https://doi.org/10.15625/0866-708X/48/2/1132).

**Primary URLs:** [publisher record](https://vjs.ac.vn/jst/article/view/1132); [Vietnamese PDF with English summary](https://vjs.ac.vn/jst/article/download/1132/pdf(Vietnamese)).

**Access:** **Full text read**, Vietnamese model/controller description, comparison and conclusions, plus English summary. PDF and extracted text downloaded locally.

**What it did:** Simulated fuzzy and HA controllers in MATLAB/Simulink for an industrial furnace represented as a first-order-plus-delay plant, including changing setpoints and load disturbances. Discusses response-time improvements and acknowledges cases where overshoot is not improved.

**Relevance/limits:** Direct prior HAC temperature-control comparison. It prevents a “first HAC thermal controller” claim. Does not constitute robot-board or IMU hardware validation, and does not verify equal optimizer budgets.

**Metadata caution:** Printed PDF says volume 48, number 2, **2010**; web migration date/citation widget says 2012. Use printed issue year. PDF first-page range says 109–121, but the supplied file includes a final page numbered 122; pages are deliberately omitted pending author/editor verification. “Perfomace” is the publisher's misspelling, preserved in BibTeX.

### tello2023

**Citation:** Juan Manuel Tello, Rafael Antonio Ceballos, Gustavo Alonso Acosta. “A Comparative Study of Classic Proportional-Integral and Fuzzy Control Approaches for Temperature Regulation in a Microbiological Incubator.” *I+T+C: Investigacion, Tecnologia y Ciencia* **1**(17) (2023). DOI [10.57173/ritc.v1n17a9](https://doi.org/10.57173/ritc.v1n17a9).

**Primary URL:** [publisher record and abstract](https://revistas.unicomfacauca.edu.co/ojs/index.php/itc/article/view/396).

**Access:** **Abstract only**; publisher page opened successfully. PDF-view wrapper opened but did not expose content; direct PDF download timed out. Do not label the PDF as read.

**What it did:** Built a microbiological-incubator prototype and compared implemented PI and fuzzy-inference temperature controllers. The abstract reports satisfactory responses for both, with process-dependent selection.

**Relevance/limits:** Supports experimental PI/fuzzy thermal comparison outside IMUs and cautious, application-dependent conclusions. No verified tuning-budget parity, statistical significance, or quantitative superiority is claimed here. The abstract alone is insufficient for detailed methodological comparisons.

### prikhodko2013

**Citation:** Igor P. Prikhodko, Alexander A. Trusov, Andrei M. Shkel. “Compensation of Drifts in High-Q MEMS Gyroscopes Using Temperature Self-Sensing.” *Sensors and Actuators A: Physical* **201**, 517–524 (2013). DOI [10.1016/j.sna.2012.12.024](https://doi.org/10.1016/j.sna.2012.12.024).

**Primary URLs:** [publisher](https://www.sciencedirect.com/science/article/pii/S0924424712007613); [author-hosted complete proof PDF](https://bpb-us-e2.wpmucdn.com/faculty.sites.uci.edu/dist/e/700/files/2013/09/prikhodko-trusov-shkel-sna2013.pdf).

**Access:** **Full text read**, author-hosted eight-page article-in-press PDF; final volume/pages verified by publisher-deposited Crossref metadata stored locally. PDF opened through browser tool; not bundled locally.

**What it did:** Used the temperature dependence of drive-mode resonant frequency as an internal thermometer and a predictive first-order drift model to compensate bias and scale factor in a high-Q vacuum-packaged quadruple-mass gyroscope. Demonstrated drift compensation, gyrocompassing and turn-on behavior; discussed lag limits of an external thermistor.

**Relevance/limits:** Establishes model-based compensation as a distinct approach and motivates attention to thermal transients. This specialized high-Q gyroscope does not imply the same numerical performance for BMI088; it does not validate our temperature-rate calibration gate.

### px4heater

**Citation/source:** PX4 Development Team. *PX4 Autopilot: Heater Driver Implementation (`heater.cpp`)*, main-branch snapshot accessed 23 October 2026.

**Primary URLs:** [official code page](https://github.com/PX4/PX4-Autopilot/blob/main/src/drivers/heater/heater.cpp); [raw code opened/read](https://raw.githubusercontent.com/PX4/PX4-Autopilot/main/src/drivers/heater/heater.cpp).

**Access:** **Complete source file read**, local snapshot `literature/px4heater.cpp`; SHA-256 in manifest. Citation is an access-dated moving-branch snapshot, not a claim about historical releases. Pin an upstream commit before submission if precise reproducibility is needed.

**What it does:** PI and feed-forward heater time-on calculation, output clipping, temperature-ready indication and configured supply-voltage compensation. Snapshot lines 455–467 form a ratio of nominal to supplied voltage and multiply time-on by its square when supply exceeds nominal. With nominal voltage configured, stale battery status disables heating.

**Relevance/limits:** Direct prior implementation of the squared-voltage normalization principle. State the principle as established practice, while describing our below-nominal compensation/saturation behavior from our own code. Do not claim a new feed-forward law or assert the drivers are operationally identical.

### djitypec

**Citation:** DJI. *RoboMaster Development Board Type C: User Manual*, v1.0, January 2020.

**Primary URL:** [official DJI CDN PDF](https://rm-static.djicdn.com/tem/35228/RoboMaster%20Development%20Board%20Type%20C%20User%20Manual.pdf).

**Access:** **Full document available and relevant pages read**, 21 PDF pages; downloaded/extracted locally. Cover establishes version/date. Printed pp. 15–16 show BMI088 and heater circuit.

**What it documents:** Commercial robot development board with BMI088, SPI interface, dedicated heat-power circuitry and timer-controlled MOSFET heater drive.

**Relevance/limits:** Proves an existing robot-controller heater design. This Type C is STM32F407 based; it is not evidence of our board's STM32H723 hardware, our resistor bank, or the same electrical power. Avoid copying schematic values into the present board description.

### djicode

**Citation/source:** RoboMaster. *Development-Board-C-Examples: Standard Robot Inertial Navigation Task (`INS_task.c`)*, official repository master-branch snapshot accessed 23 October 2026.

**Primary URLs:** [official code page](https://github.com/RoboMaster/Development-Board-C-Examples/blob/master/20.standard_robot/application/INS_task.c); [raw source](https://raw.githubusercontent.com/RoboMaster/Development-Board-C-Examples/master/20.standard_robot/application/INS_task.c).

**Access:** **Complete source downloaded; relevant temperature-control function read**, `literature/djicode.c`. Browser raw open reported unsupported content type; direct HTTP retrieval returned 200 and source was inspected. Code may contain non-UTF8 comments; logic was read directly.

**What it does:** `imu_temp_control` applies maximum-power warm-up, detects temperature above target over repeated calls, then switches to PID and initializes the integral output. Negative PID output is clipped to zero.

**Relevance/limits:** Establishes boost-then-PID as prior robot-firmware practice. This is not a formal experimentally benchmarked controller paper, and the count threshold is not elapsed time without a verified call period. No publication year is invented for a moving branch.

### taprootheater

**Citation/source:** Advanced Robotics at the University of Washington. *Taproot: ImuHeater Class Documentation*, official API documentation accessed 23 October 2026.

**Primary URL:** [ImuHeater API](https://aruw.gitlab.io/controls/taproot/api/classtap_1_1communication_1_1sensors_1_1imu__heater_1_1_imu_heater.html).

**Access:** **Complete API page read**, local HTML snapshot. This is API documentation, not the underlying implementation file; do not label it a full controller-source review.

**What it documents:** Heater-timer initialization, `runTemperatureController(float temperature)` explicitly documented as running a PID temperature controller, and a desired-temperature setter.

**Relevance/limits:** Independent robotics software precedent for IMU heating. Does not establish precise gains, heater update rate, voltage compensation, calibration-gate behavior or measured tracking performance. No source publication date is asserted.

### tipcb

**Citation:** Ben Kasemsadeh, Aaron Heng, Amit Ashara. *Temperature Sensors: PCB Guidelines for Surface Mount Devices*. Texas Instruments application report SNOA967A, July 2017, revised January 2019.

**Primary URL:** [manufacturer PDF](https://www.ti.com/lit/an/snoa967a/snoa967a.pdf).

**Access:** **Full document available; relevant design sections read**, 22-page PDF and extracted text stored locally. Section 2.3, printed p. 14, discusses an isolation island created by routing a partial cut around a surface-mount temperature sensor.

**What it does:** Discusses heat-transfer paths, placement, copper and isolation for PCB-mounted temperature sensing. Explains reduction of conductive coupling by an air gap around an island.

**Relevance/limits:** Supports general PCB thermal-isolation rationale. It is not an IMU-specific design prescription, does not validate the present geometry and does not establish thermal uniformity in the BMI088 package. Our island dimensions remain source-board facts.

### bmi088

**Citation:** Bosch Sensortec. *BMI088: Data Sheet*, revision 1.9, document BST-BMI088-DS000-19, January 2024.

**Primary URL:** [manufacturer PDF](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi088-ds001.pdf).

**Access:** **Full datasheet available; temperature/register sections read**, 62-page PDF and extracted text stored locally. The URL filename DS001 differs from the document identifier inside the retrieved PDF; the bibliography records the actual cover identifier/version.

**What it specifies:** Section 1.4 lists 0.125 K/LSB temperature-sensor slope and offset-error specification. Section 5.3.7 gives the 11-bit temperature-register conversion and explicitly states an update every 1.28 s.

**Relevance/limits:** Primary support for slow/coarse measured temperature and held samples. Resolution is not absolute accuracy. A controller callback or repeated SPI read faster than 1.28 s does not create independent new temperature observations.

## Candidates and unresolved search leads excluded from refs.bib

- **TDK InvenSense AN-000393**, *IMU PCB Design and MEMS Assembly Guidelines*, search-indexed revision 1.1. Indexed section 3.6 recommends reducing thermal gradients and separating unwanted heat sources from IMUs. Direct PDF open failed; direct HTTP returned **404** on 23 October 2026. Excluded rather than treating indexed text as a full read. Candidate URL: https://invensense.tdk.com/wp-content/uploads/2023/05/an-000393_imu-pcb-design-and-mems-assembly-guidelines.pdf . TI is a verified general-thermal source, not a substitute IMU-specific validation.
- **“Robust MEMS Temperature Control Platform With GA PSO-Fuzzy PID Control”**, IEEE Xplore document 11075945, indexed 2025. Search abstract mentions experimental results, so this is a material counterexample to an unqualified claim that newer fuzzy MEMS thermal control is only simulated. Author list, DOI, full text and precise hardware were not verified in this pass. Excluded; review before any novelty/exhaustiveness statement. Candidate: https://ieeexplore.ieee.org/abstract/document/11075945/ .
- **“High-Speed Temperature Control Method for MEMS Thermal Gravimetric Analyzer Based on Dual Fuzzy PID Control”**, *Micromachines* 14, 929 (2023), is not an inertial sensor. Search output mentions experiments. Excluded pending direct primary full-text review; its existence further discourages broad “all fuzzy MEMS thermal work is simulation” wording.
- **“A Temperature Control System of Micro-Gyroscope”**, Xia-related 2010 work, must not be conflated with `xia2009`. No second Xia article is cited without verified metadata. The requested 2009 DOI resolves unambiguously to the above Sensors paper.
- **Ho and Wechler (1992)** extended hedge algebras, DOI 10.1016/0165-0114(92)90237-X, and **Ho/Lan (2006)** overview are referenced by retrieved work. Their complete primary articles were not opened/read in this pass, so they are excluded rather than inflating the bibliography through second-hand citations.

## Remaining author/reviewer checks

Before submission, retrieve the complete older HA papers, pin code references to upstream commits, resolve the furnace pagination/English-title presentation, and review newer experimental fuzzy MEMS work. Confirm author name parsing for Vietnamese names using the original author-preferred forms. The present register verifies sources for a cautious draft; it does not establish global novelty or a quantitative advantage for HAC.
