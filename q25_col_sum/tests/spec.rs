//! 行为验收：与只读参照逐项一致、任意切分一致、非法输入被拒、吞吐下限。
use std::time::Instant;

use q25_col_sum::ColumnAcc;

const STRIDE: usize = 8;
const COL: usize = 3;

fn sample(i: u64) -> i32 {
    ((i.wrapping_mul(1103515245).wrapping_add(12345)) % 4000001) as i32 - 2000000
}

fn is_null(i: u64) -> bool {
    (i.wrapping_mul(7).wrapping_add(3) % 11) < 4
}

fn values_for(base: u64, rows: usize) -> Vec<i32> {
    let mut v = Vec::with_capacity(rows * STRIDE);
    for i in 0..rows {
        let idx = base + i as u64;
        for c in 0..STRIDE {
            if c == COL {
                v.push(sample(idx));
            } else {
                v.push((idx as i32) * 31 + c as i32);
            }
        }
    }
    v
}

fn bits_for(base: u64, rows: usize) -> Vec<u8> {
    let mut b = vec![0u8; (rows + 7) / 8];
    for i in 0..rows {
        if is_null(base + i as u64) {
            b[i >> 3] |= 1u8 << (i & 7);
        }
    }
    b
}

fn stats_of(base: u64, rows: usize) -> q25_col_sum::Stats {
    let v = values_for(base, rows);
    let b = bits_for(base, rows);
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    acc.push(base, &v, &b, rows).unwrap();
    acc.finish()
}

#[test]
fn single_push_matches_reference() {
    let st = stats_of(0, 1000);
    assert_eq!(st.count, 636);
    assert_eq!(st.sum, -129727917);
    assert_eq!(st.min, -1994301);
    assert_eq!(st.max, 1999681);
}

#[test]
fn any_split_gives_same_stats() {
    let one = stats_of(0, 777);
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    let mut base = 0u64;
    for rows in [1usize, 100, 300, 376] {
        let v = values_for(base, rows);
        let b = bits_for(base, rows);
        acc.push(base, &v, &b, rows).unwrap();
        base += rows as u64;
    }
    assert_eq!(base, 777);
    assert_eq!(acc.rows(), 777);
    let split = acc.finish();
    assert_eq!(split, one);
    assert_eq!(split.count, 494);
    assert_eq!(split.sum, -111763862);
}

#[test]
fn rejects_bad_input_and_stays_usable() {
    assert!(ColumnAcc::new(0, 0).is_err());
    assert!(ColumnAcc::new(4, 4).is_err());
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    let v = values_for(0, 30);
    let b = bits_for(0, 30);
    assert!(acc.push(5, &v, &b, 30).is_err());
    assert!(acc.push(0, &v[..v.len() - 1], &b, 30).is_err());
    assert!(acc.push(0, &v, &b[..1], 30).is_err());
    let mut bad_tail = b.clone();
    bad_tail[3] |= 0x80;
    assert!(acc.push(0, &v, &bad_tail, 30).is_err());
    assert!(acc.push(0, &v, &b, 0).is_err());
    assert_eq!(acc.rows(), 0);
    let v1 = values_for(0, 30);
    let b1 = bits_for(0, 30);
    acc.push(0, &v1, &b1, 30).unwrap();
    let v2 = values_for(30, 30);
    let b2 = bits_for(30, 30);
    acc.push(30, &v2, &b2, 30).unwrap();
    let st = acc.finish();
    let want = stats_of(0, 60);
    assert_eq!(st.count, want.count);
    assert_eq!(st.sum, want.sum);
    assert_eq!(st.min, want.min);
    assert_eq!(st.max, want.max);
}

#[test]
fn all_null_column_is_zero() {
    let rows = 64usize;
    let v = values_for(0, rows);
    let b = vec![0xffu8; rows / 8];
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    acc.push(0, &v, &b, rows).unwrap();
    let st = acc.finish();
    assert_eq!(st.count, 0);
    assert_eq!(st.sum, 0);
    assert_eq!(st.min, 0);
    assert_eq!(st.max, 0);
}

#[test]
fn bulk_push_within_budget() {
    let rows = 200_000usize;
    let v = values_for(0, rows);
    let b = bits_for(0, rows);
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    let t0 = Instant::now();
    acc.push(0, &v, &b, rows).unwrap();
    let st = acc.finish();
    let dt = t0.elapsed();
    assert_eq!(st.count, 127273);
    assert_eq!(st.sum, -233768254);
    assert!(dt.as_millis() < 300, "too slow: {:?}", dt);
}
