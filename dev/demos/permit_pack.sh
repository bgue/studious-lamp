# shellcheck shell=bash
# Sourced by the demos that request a permit. A project has permit kinds only while it pins a permit
# package (ADR-0081). The caller defines `tl`, `as`, `fail` and `PROJECT`.
permit_pack() { # permit_pack AUTHOR ADMIN: publish the shipped pack and pin it; ADMIN is not AUTHOR
  local author="$1" admin="$2" pack="co.throughline.permits" version="1.0.0" act
  as "$author" tl schema package draft "schema/fixtures/packages/$pack@$version.yaml" >/dev/null || fail "drafting the permit pack"
  for act in analyse submit; do as "$author" tl schema package "$act" "$pack@$version" >/dev/null || fail "$act of the permit pack"; done
  for act in approve publish; do as "$admin" tl schema package "$act" "$pack@$version" >/dev/null || fail "$act of the permit pack"; done
  as "$admin" tl schema adopt "$PROJECT" "$pack" "$version" >/dev/null || fail "pinning the permit pack"
}
