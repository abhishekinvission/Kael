M=$1
.venv/bin/python -m mlx_lm lora --model mlx-community/$M --train --data data --iters 60 --batch-size 1 --num-layers 16 --max-seq-length 512 --grad-checkpoint --steps-per-report 20 --steps-per-eval 1000 --adapter-path adapters/$M > log_$M.txt 2>&1 &
P=$!; PEAK=0; T0=$(date +%s)
while kill -0 $P 2>/dev/null; do
  F=$(footprint -p $P 2>/dev/null | awk '/Footprint:/ {print $(NF-5); exit}' ); U=$(footprint -p $P 2>/dev/null | awk '/Footprint:/ {print $(NF-4); exit}')
  [[ "$U" == "GB" ]] && F=$(echo "$F*1024" | bc); F=${F%.*}; [[ -n "$F" && "$F" -gt "$PEAK" ]] && PEAK=$F
  sleep 2
done
echo "$M: $(( $(date +%s) - T0 ))s for 60 steps, peak memory ${PEAK} MB, tok/s: $(grep -oE '▼|▲' -c log_$M.txt) reports; $(sed 's/\x1b\[[0-9;]*m//g' log_$M.txt | grep -E '^ +[0-9]+ +[0-9.]+ [▼▲]' | tail -2 | tr '\n' ' ')"
