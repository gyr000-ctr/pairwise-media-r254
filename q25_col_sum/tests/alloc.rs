//! 资源验收：热路径不得分配堆内存（本文件单独成一个测试二进制，避免并发噪声）。
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};

use q25_col_sum::ColumnAcc;

static ALLOCATED: AtomicUsize = AtomicUsize::new(0);

struct Counting;

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        ALLOCATED.fetch_add(layout.size(), Ordering::Relaxed);
        System.alloc(layout)
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout)
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        ALLOCATED.fetch_add(layout.size(), Ordering::Relaxed);
        System.alloc_zeroed(layout)
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        ALLOCATED.fetch_add(new_size, Ordering::Relaxed);
        System.realloc(ptr, layout, new_size)
    }
}

#[global_allocator]
static ALLOC: Counting = Counting;

const STRIDE: usize = 8;
const COL: usize = 3;

fn sample(i: u64) -> i32 {
    ((i.wrapping_mul(1103515245).wrapping_add(12345)) % 4000001) as i32 - 2000000
}

#[test]
fn hot_path_allocates_nothing() {
    let rows = 400_000usize;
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
    let mut acc = ColumnAcc::new(STRIDE, COL).unwrap();
    let before = ALLOCATED.load(Ordering::Relaxed);
    acc.push(0, &values, &bits, rows).unwrap();
    let st = acc.finish();
    let delta = ALLOCATED.load(Ordering::Relaxed).saturating_sub(before);
    assert_eq!(st.count, 254545);
    assert_eq!(st.sum, -27724807);
    assert!(delta <= 4096, "hot path allocated {} bytes", delta);
}
