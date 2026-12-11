//! 吞吐指标：单批送入的耗时与行速率。
use std::time::Instant;

use q25_col_sum::ColumnAcc;

const STRIDE: usize = 8;
const COL: usize = 3;

fn sample(i: u64) -> i32 {
    ((i.wrapping_mul(1103515245).wrapping_add(12345)) % 4000001) as i32 - 2000000
}

fn main() {
    let rows = 2_000_000usize;
    let mut values = Vec::with_capacity(rows * STRIDE);
    for i in 0..rows {
        let idx = i as u64;
        for c in 0..STRIDE {
            if c == COL {
                values.push(sample(idx));
            } else {
                values.push((idx as i32) * 31 + c as i32);
            }
        }
    }
    let mut bits = vec![0u8; (rows + 7) / 8];
    for i in 0..rows {
        if (i as u64 * 7 + 3) % 11 < 4 {
            bits[i >> 3] |= 1u8 << (i & 7);
        }
    }
    let mut best = f64::MAX;
    for _ in 0..3 {
        let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
        let t0 = Instant::now();
        acc.push(0, &values, &bits, rows).unwrap();
        let st = acc.finish();
        let dt = t0.elapsed().as_secs_f64();
        if dt < best {
            best = dt;
        }
        println!(
            "rows={} count={} sum={} {:.3} ms {:.1} Mrow/s",
            rows,
            st.count,
            st.sum,
            dt * 1e3,
            rows as f64 / dt / 1e6
        );
    }
    println!("best {:.3} ms", best * 1e3);
}
