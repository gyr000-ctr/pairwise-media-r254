//! 列式采样批的统计累加器。
//!
//! 数据形状
//! --------
//! 一批采样按行存放，每行 `stride` 个 i32 分量；本累加器只统计第 `col` 列。
//! 空值用位图表示，位 i 为 1 表示第 i 行为空。位图按每次送入的行段单独给出，
//! 长度必须恰为 `(rows + 7) / 8`，且末字节里超出 `rows` 的高位必须为 0。
//!
//! 约束
//! ----
//! * `new(stride, col)`：`stride` 必须大于 0，`col` 必须小于 `stride`。
//! * `push(row_base, values, null_bits, rows)`：`row_base` 必须等于此前已送入的行数，
//!   `rows` 必须大于 0，`values.len()` 必须等于 `rows * stride`，`null_bits` 长度必须
//!   符合上面的约定；任一不满足返回 `Err`，且累加器状态与已送入行数不得变化。
//! * 送入顺序由调用方通过 `row_base` 保证连续，任意切分粒度都必须得到相同的统计结果。
//! * 只统计非空行；`sum` 为精确整数和；全为空时 `count == 0` 且 `min == max == 0`。
//! * 热路径不得分配堆内存。

/// 一列的统计结果。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Stats {
    pub count: u64,
    pub sum: i64,
    pub min: i32,
    pub max: i32,
}

/// 形状、位图或行序不自洽。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    BadShape,
    BadBitmap,
    BadRowBase,
}

/// 流式列累加器。
#[derive(Debug, Clone, Copy)]
pub struct ColumnAcc {
    _unit: (),
}

impl ColumnAcc {
    /// 新建一个只统计第 `col` 列的累加器。
    pub fn new(stride: usize, col: usize) -> Result<Self, Error> {
        todo!()
    }

    /// 送入一段从第 `row_base` 行开始的行段。
    pub fn push(
        &mut self,
        row_base: u64,
        values: &[i32],
        null_bits: &[u8],
        rows: usize,
    ) -> Result<(), Error> {
        todo!()
    }

    /// 已送入的总行数。
    pub fn rows(&self) -> u64 {
        todo!()
    }

    /// 取出当前统计结果。
    pub fn finish(&self) -> Stats {
        todo!()
    }
}
