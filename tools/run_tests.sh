#!/usr/bin/env bash
# Build and run the full regression. Requires iverilog and python3.
#   ./tools/run_tests.sh            run everything
#   ./tools/run_tests.sh --vcd      also dump riscv_pipeline.vcd
set -u

cd "$(dirname "$0")/.."
RTL="src/alu.v src/control_unit.v src/data_path.v src/instruction_memory.v
     src/register_file.v src/branch_predictor.v src/top_riscv.v"
TB="tb/tb_top_riscv.v"
PLUS=""
[ "${1:-}" = "--vcd" ] && PLUS="+vcd"

mkdir -p build
fail=0

run() {                       # run <name.s> <bpred 0|1>
    local src="$1" bp="$2" base
    base=$(basename "$src" .s)
    python3 tools/asm.py "tests/$base.s" "tests/$base.hex" --pad=256 >/dev/null || return 1
    cp "tests/$base.hex" tests/program.hex
    iverilog -g2005 -Isrc -Ptb_top_riscv.BPRED="$bp" -o "build/${base}_bp${bp}.vvp" \
        $RTL $TB 2>&1 | grep -v '^$' && return 1
    vvp "build/${base}_bp${bp}.vvp" $PLUS 2>&1 | grep -Ev 'VCD info|^$'
}

for prog in test_all bench_loop; do
    for bp in 1 0; do
        echo "### $prog  (predictor=$bp)"
        out=$(run "$prog" "$bp")
        echo "$out"
        echo "$out" | grep -q "RESULT        : PASS" || { fail=1; echo ">>> $prog bp=$bp FAILED"; }
    done
done

echo
if [ "$fail" -eq 0 ]; then
    echo "ALL REGRESSIONS PASSED"
else
    echo "REGRESSIONS FAILED"
fi
exit $fail
