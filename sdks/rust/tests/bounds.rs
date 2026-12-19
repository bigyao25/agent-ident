//! Input and output limits.
use agent_ident::*;
#[test]
fn limits() {
    for (name, h, n) in [
        ("user-agent", Header::UserAgent, 512),
        ("originator", Header::Originator, 128),
    ] {
        for b in 0..=255 {
            let raw = vec![b; n];
            assert_eq!(
                Signals::from_headers([(name, &raw)]).get(h).is_some(),
                (33..=126).contains(&b)
            );
        }
        assert_eq!(
            Signals::from_headers([(name, format!("{} ", "a".repeat(n)))]).get(h),
            None
        );
    }
    for size in 1..=32 {
        let version = format!("1-{}", "a".repeat(size));
        let result = identify([("user-agent", format!("curl/{version}+abc"))]);
        assert_eq!(
            result.http.and_then(|v| v.version),
            (size <= 30).then_some(version)
        );
    }
}

#[test]
fn canonical_signals_and_redacted_debug() {
    use Header::*;
    let names = [
        "x-stainless-runtime-version",
        "x-stainless-runtime",
        "x-stainless-arch",
        "x-stainless-os",
        "x-stainless-package-version",
        "x-stainless-lang",
        "x-app",
        "originator",
        "user-agent",
    ];
    let signals = Signals::from_headers(names.map(|n| (n, "private-value")));
    assert_eq!(
        signals.iter().map(|(h, _)| h).collect::<Vec<_>>(),
        [
            UserAgent,
            Originator,
            XApp,
            StainlessLang,
            StainlessPackageVersion,
            StainlessOs,
            StainlessArch,
            StainlessRuntime,
            StainlessRuntimeVersion
        ]
    );
    assert!(!format!("{signals:?}").contains("private-value"));
    let repeated = Signals::from_headers([
        ("User-Agent", "a"),
        ("user-agent", "b"),
        ("USER-AGENT", "c"),
    ]);
    assert_eq!(repeated.get(UserAgent), None);
}

#[cfg(feature = "custom-rules")]
#[test]
fn rule_tables_reject_invalid_evidence() {
    use Condition::*;
    let engine = Engine::builtin();
    let first = engine.rules()[0];
    assert!(
        matches!(engine.with_rules(&[first]),Err(RuleError{rule,reason:"duplicate rule ID"}) if rule==first.id)
    );
    let changed = Rule {
        confidence: if first.confidence == Confidence::High {
            Confidence::Medium
        } else {
            Confidence::High
        },
        ..first
    };
    assert!(Engine::from_rules(vec![changed]).is_err());
    assert!(Engine::from_rules(vec![first, first]).is_err());
    let app = engine
        .rules()
        .iter()
        .find(|r| r.dimension == Dimension::App)
        .copied()
        .unwrap_or(first);
    let invalid = [
        Rule {
            dimension: Dimension::Surface,
            surface: None,
            extractor: None,
            ..app
        },
        Rule {
            product: agent_ident::Product {
                id: "unqualified",
                ..app.product
            },
            ..app
        },
        Rule {
            conditions: &[Lead("Foo"), Product(&["Foo"], None, None)],
            ..app
        },
        Rule {
            conditions: &[Product(&["Chrome"], None, None)],
            ..app
        },
        Rule {
            conditions: &[Header(agent_ident::Header::XApp, &["unknown"])],
            extractor: None,
            ..app
        },
        Rule {
            conditions: &[Lead("Foo")],
            extractor: Some(Extractor::Next),
            ..app
        },
    ];
    for rule in invalid {
        assert!(
            Engine::from_rules(vec![Rule {
                id: "demo.example.ua",
                ..rule
            }])
            .is_err()
        );
    }
}
