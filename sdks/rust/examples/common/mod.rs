use serde_json::Value;

type Headers = Vec<(String, Vec<u8>)>;
pub fn headers(input: &Value) -> Result<Headers, Box<dyn std::error::Error>> {
    let mut result = vec![];
    for pair in input["headers"].as_array().ok_or("missing headers")? {
        let name = pair[0].as_str().ok_or("invalid header name")?;
        let bytes = if let Some(s) = pair[1].as_str() {
            s.as_bytes().to_vec()
        } else {
            let hex = pair[1]["hex"].as_str().ok_or("missing hex")?;
            if !hex.is_ascii() || hex.len() % 2 != 0 {
                return Err("invalid hex".into());
            }
            (0..hex.len())
                .step_by(2)
                .map(|i| u8::from_str_radix(&hex[i..i + 2], 16))
                .collect::<Result<Vec<_>, _>>()?
        };
        result.push((name.to_owned(), bytes))
    }
    Ok(result)
}
