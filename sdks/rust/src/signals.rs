macro_rules! headers {
    ($($id:ident => $name:literal),+ $(,)?) => {
        /// Supported header names in canonical order.
        #[derive(Debug, Clone, Copy, PartialEq, Eq)]
        pub enum Header {
            $(#[doc = $name] $id),+
        }
        const HEADERS: [(Header, &str); 9] = [$( (Header::$id, $name) ),+];
    };
}

headers! {
    UserAgent => "user-agent",
    Originator => "originator",
    XApp => "x-app",
    StainlessLang => "x-stainless-lang",
    StainlessPackageVersion => "x-stainless-package-version",
    StainlessOs => "x-stainless-os",
    StainlessArch => "x-stainless-arch",
    StainlessRuntime => "x-stainless-runtime",
    StainlessRuntimeVersion => "x-stainless-runtime-version",
}

/// Validated signals. Repeated names are always absent.
#[derive(Default, Clone)]
pub struct Signals([Option<String>; 9]);
impl Signals {
    /// Validate raw header bytes before trimming spaces.
    pub fn from_headers<I, N, V>(headers: I) -> Self
    where
        I: IntoIterator<Item = (N, V)>,
        N: AsRef<[u8]>,
        V: AsRef<[u8]>,
    {
        let mut result = Self::default();
        let mut seen = [false; 9];
        for (name, value) in headers {
            let Some(i) = HEADERS
                .iter()
                .position(|(_, n)| name.as_ref().eq_ignore_ascii_case(n.as_bytes()))
            else {
                continue;
            };
            let v = value.as_ref();
            let limit = if i == 0 { 512 } else { 128 };
            result.0[i] = if std::mem::replace(&mut seen[i], true)
                || v.len() > limit
                || !v.iter().all(|b| (32..=126).contains(b))
            {
                None
            } else {
                std::str::from_utf8(v)
                    .ok()
                    .map(str::trim)
                    .filter(|s| !s.is_empty())
                    .map(str::to_owned)
            };
        }
        result
    }
    /// Look up a signal by header.
    pub fn get(&self, h: Header) -> Option<&str> {
        self.0[h as usize].as_deref()
    }
    /// Iterate present signals in canonical order.
    pub fn iter(&self) -> impl Iterator<Item = (Header, &str)> {
        HEADERS
            .into_iter()
            .filter_map(|(h, _)| self.get(h).map(|v| (h, v)))
    }
}

impl std::fmt::Debug for Signals {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_set().entries(self.iter().map(|(h, _)| h)).finish()
    }
}
