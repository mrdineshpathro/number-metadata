# Bash completion for phone-metadata (local file; source it from ~/.bashrc)
_phone_metadata() {
  local cur opts
  COMPREPLY=()
  cur="${COMP_WORDS[COMP_CWORD]}"
  opts="--region --format --json --fields --redact --plain --no-color --no-banner --no-config --strict-e164 --check --short --stdin --batch --batch-stdin --interactive --list-regions --calling-code-info --region-info --doctor --self-test --explain --version --help --web-links --open-web-search --web-provider --web-category --query-format --web-site --confirm-web-search --lang --language --display-digits --color --compare --find-duplicates --max-line-length --max-batch-entries"
  COMPREPLY=( $(compgen -W "${opts}" -- "${cur}") )
  return 0
}
complete -F _phone_metadata phone-metadata
