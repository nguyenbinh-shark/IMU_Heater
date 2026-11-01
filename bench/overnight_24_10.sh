#!/usr/bin/env bash
# Overnight 23-24/10: wait for the board to rest after the AC came back on, resume E3a
# from run index 5, then E3c and E1. Each step starts only if the previous one ended cleanly.
set -u
cd /p/Prj_STM32/IMU_Heater/bench
D=../data
LOG=$D/E3a_4fam_noFF_24V_console.log
stamp=$(date +%Y%m%d_%H%M%S)

echo "rest wait start $(date '+%F %T')"
python -X utf8 -u wait_rest.py --stlink --window 1200 --slope 0.01 --max-wait 10800 \
    --log $D/rest_before_E3a_resume_$stamp.csv > $D/rest_before_E3a_resume_$stamp.log 2>&1
echo "rest wait exit $? $(date '+%F %T'): $(tail -1 $D/rest_before_E3a_resume_$stamp.log)"
while tasklist | grep -qi openocd; do sleep 5; done
sleep 5

MARK="=== RESUME $(date) from index 5 (after AC back on; board rested, slope <= 0.01 K/min over 1200 s) ==="
echo "$MARK" >> $LOG
python -X utf8 -u run_plan.py plans/E3a_4fam_noFF_24V.json --stlink --room 26 --yes \
    --resume $D/20261023_134657_E3a_4fam_noFF_24V --start 5 \
    --resume-reason "operator power cut 17:14-21:00, AC back on ~22:55; idle reference retaken after a rest check (IMU and MCU within 0.01 K/min over 1200 s); run index 5 had not started" \
    >> $LOG 2>&1
since=$(awk -v m="$MARK" 'index($0, m) { f = 1 } f' $LOG)
if ! echo "$since" | grep -q "^Session:" || echo "$since" | grep -q -E "Stopping|Traceback|Interrupted"; then
    echo "E3a did not finish cleanly $(date '+%F %T'); E3c/E1 not started"
    exit 2
fi
echo "E3a finished $(date '+%F %T')"
while tasklist | grep -qi openocd; do sleep 5; done
sleep 10

echo "E3c start $(date '+%F %T')"
python -X utf8 -u run_plan.py plans/E3c_HACdu_onboard_vs_pc.json --stlink --room 26 --yes --seed 20261024 \
    > $D/E3c_HACdu_console.log 2>&1
if ! grep -q "^Session:" $D/E3c_HACdu_console.log || grep -q -E "Stopping|Traceback" $D/E3c_HACdu_console.log; then
    echo "E3c did not finish cleanly $(date '+%F %T'); E1 not started"
    exit 3
fi
while tasklist | grep -qi openocd; do sleep 5; done
sleep 10

echo "E1 start $(date '+%F %T')"
python -X utf8 -u run_plan.py plans/E1_step_identification.json --stlink --room 26 --yes \
    > $D/E1_step_console.log 2>&1
if grep -q "^Session:" $D/E1_step_console.log && ! grep -q -E "Stopping|Traceback" $D/E1_step_console.log; then
    echo "E1 finished $(date '+%F %T')"
else
    echo "E1 did not finish cleanly $(date '+%F %T')"
    exit 4
fi
