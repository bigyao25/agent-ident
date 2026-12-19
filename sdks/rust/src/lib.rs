//! Identify AI coding agents, desktop clients, SDKs and HTTP libraries from
//! HTTP request headers.
//!
//! The behaviour is specified in the repository's `spec/` directory and the
//! embedded ruleset is generated from `data/`. Results are intended for
//! observability only: request headers can be forged, so never use them for
//! authentication, authorization, billing or rate limiting.
//!
//! Pass raw header pairs to preserve duplicates.
//!
//! ```
//! use agent_ident::{identify, Status};
//! let result = identify([("User-Agent", "curl/8.7.1+build")]);
//! assert_eq!(result.status, Status::Matched);
//! assert_eq!(result.http.and_then(|h| h.version).as_deref(), Some("8.7.1"));
//! ```
//!
//! The optional `serde` feature enables serialization. The unstable
//! `custom-rules` feature validates static rules when constructing the engine.

#[cfg(feature = "custom-rules")]
mod custom;
#[cfg(feature = "custom-rules")]
pub use custom::RuleError;
mod engine;
mod generated;
mod model;
mod resolve;
mod signals;
mod ua;
mod version;
pub use engine::Engine;
#[cfg(feature = "custom-rules")]
pub use engine::{Condition, Extractor, Product, Rule};
pub use model::*;
pub use signals::{Header, Signals};
/// Embedded snapshot version.
pub const RULESET_VERSION: &str = generated::RULESET_VERSION;
/// Supported data format.
pub const FORMAT_VERSION: u32 = 1;
/// Extract signals and apply the built-in matching and resolution policy.
pub fn identify<I, N, V>(headers: I) -> Identification
where
    I: IntoIterator<Item = (N, V)>,
    N: AsRef<[u8]>,
    V: AsRef<[u8]>,
{
    Engine::builtin().identify(&Signals::from_headers(headers))
}
