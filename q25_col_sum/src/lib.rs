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
    stride: usize,
    col: usize,
    rows_seen: u64,
    count: u64,
    sum: i64,
    min: i32,
    max: i32,
}

impl ColumnAcc {
    /// 新建一个只统计第 `col` 列的累加器。
    pub fn new(stride: usize, col: usize) -> Result<Self, Error> {
        if stride == 0 || col >= stride {
            return Err(Error::BadShape);
        }
        Ok(Self {
            stride,
            col,
            rows_seen: 0,
            count: 0,
            sum: 0,
            // count == 0 时哨兵值不参与输出，finish 统一归零。
            min: i32::MAX,
            max: i32::MIN,
        })
    }

    /// 送入一段从第 `row_base` 行开始的行段。
    pub fn push(
        &mut self,
        row_base: u64,
        values: &[i32],
        null_bits: &[u8],
        rows: usize,
    ) -> Result<(), Error> {
        // 全部校验先于任何状态修改：任一项不通过，累加器保持原状。
        if rows == 0 {
            return Err(Error::BadShape);
        }
        if row_base != self.rows_seen {
            return Err(Error::BadRowBase);
        }
        let need = rows.checked_mul(self.stride).ok_or(Error::BadShape)?;
        if values.len() != need {
            return Err(Error::BadShape);
        }
        let bitmap_len = rows.div_ceil(8);
        if null_bits.len() != bitmap_len {
            return Err(Error::BadBitmap);
        }
        let rem = rows % 8;
        if rem != 0 {
            // 末字节中超出 rows 的高位必须为 0。
            let tail = null_bits[bitmap_len - 1];
            if tail & (0xffu8 << rem) != 0 {
                return Err(Error::BadBitmap);
            }
        }

        // 热路径：纯栈上状态、定步长索引取数，无任何堆分配。
        let mut count = self.count;
        let mut sum = self.sum;
        let mut min = self.min;
        let mut max = self.max;
        let stride = self.stride;
        let col = self.col;

        // 每次处理完整的 8 行（对应位图一个字节），按 8 行一块在 values 上滑动。
        let full = rows / 8;
        let blocks = values[..full * 8 * stride].chunks_exact(8 * stride);
        for (&byte, block) in null_bits[..full].iter().zip(blocks) {
            if byte == 0 {
                // 8 行全部非空：展开取数，分支最少。
                for k in 0..8usize {
                    let v = block[k * stride + col];
                    count += 1;
                    sum = sum.wrapping_add(v as i64);
                    if v < min {
                        min = v;
                    }
                    if v > max {
                        max = v;
                    }
                }
            } else if byte != 0xff {
                // 混合：逐位判定，位为 1 表示空值。
                for k in 0..8usize {
                    let v = block[k * stride + col];
                    if byte & (1u8 << k) == 0 {
                        count += 1;
                        sum = sum.wrapping_add(v as i64);
                        if v < min {
                            min = v;
                        }
                        if v > max {
                            max = v;
                        }
                    }
                }
            }
            // byte == 0xff：8 行全空，跳过统计但行位仍由位图覆盖。
        }

        // 末段不足 8 行：其高位已在校验阶段确认全为 0。
        if rem != 0 {
            let base = full * 8 * stride;
            let byte = null_bits[full];
            for k in 0..rem {
                let v = values[base + k * stride + col];
                if byte & (1u8 << k) == 0 {
                    count += 1;
                    sum = sum.wrapping_add(v as i64);
                    if v < min {
                        min = v;
                    }
                    if v > max {
                        max = v;
                    }
                }
            }
        }

        self.count = count;
        self.sum = sum;
        self.min = min;
        self.max = max;
        self.rows_seen += rows as u64;
        Ok(())
    }

    /// 已送入的总行数。
    pub fn rows(&self) -> u64 {
        self.rows_seen
    }

    /// 取出当前统计结果。
    pub fn finish(&self) -> Stats {
        if self.count == 0 {
            Stats {
                count: 0,
                sum: 0,
                min: 0,
                max: 0,
            }
        } else {
            Stats {
                count: self.count,
                sum: self.sum,
                min: self.min,
                max: self.max,
            }
        }
    }
}
