//! exe 旁的選填設定檔 cat-cursor.txt，內容例如：`size = 220`

pub const FILE_NAME: &str = "cat-cursor.txt";
pub const DEFAULT_SIZE: u32 = 160;
const SIZES: std::ops::RangeInclusive<u32> = 48..=512;

/// 讀出貓的大小；沒寫就用預設值。
pub fn parse_size(text: &str) -> Result<u32, String> {
    let mut size = DEFAULT_SIZE;
    // 記事本存檔時可能在開頭加上 BOM
    for line in text.trim_start_matches('\u{feff}').lines() {
        let line = line.split('#').next().unwrap().trim();
        if line.is_empty() {
            continue;
        }
        size = line
            .split_once('=')
            .filter(|(key, _)| key.trim().eq_ignore_ascii_case("size"))
            .and_then(|(_, value)| value.trim().parse().ok())
            .filter(|value| SIZES.contains(value))
            .ok_or_else(|| {
                format!(
                    "看不懂這一行：{line}\n\n請寫成 size = {DEFAULT_SIZE}，數字介於 {} 到 {}。",
                    SIZES.start(),
                    SIZES.end()
                )
            })?;
    }
    Ok(size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_size_comments_and_bom() {
        assert_eq!(parse_size(""), Ok(DEFAULT_SIZE));
        assert_eq!(parse_size("\u{feff}# 大小\r\nSize = 220 # 大一點\r\n"), Ok(220));
        assert_eq!(parse_size("size=48"), Ok(48));
    }

    #[test]
    fn rejects_bad_values() {
        for text in ["size = 47", "size = 513", "size = big", "size", "width = 100", "size = -5"] {
            assert!(parse_size(text).is_err(), "{text}");
        }
    }
}
