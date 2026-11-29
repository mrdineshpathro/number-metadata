#compdef phone-metadata
# Zsh completion for phone-metadata. Place on fpath or source from ~/.zshrc.

_arguments \
  '--region[ISO numbering-plan region]:region:' \
  '--format[output format]:format:(text json jsonl csv markdown)' \
  '--json[JSON on stdout]' \
  '--fields[comma-separated fields]:fields:' \
  '--redact[mask subscriber digits]' \
  '--plain[accessible plain text]' \
  '--no-color[disable ANSI color]' \
  '--no-banner[hide attribution banner]' \
  '--stdin[read one number from stdin]' \
  '--batch-stdin[read newline-separated numbers from stdin]' \
  '--interactive[hidden terminal input]' \
  '--strict-e164[require +digits only]' \
  '--list-regions[list local regions]' \
  '--calling-code-info[calling-code catalog]:code:' \
  '--region-info[region profile]:region:' \
  '--doctor[local diagnostics]' \
  '--self-test[built-in synthetic checks]' \
  '--explain[explain possible vs valid]' \
  '--lang[interface language]:lang:(en es hi)' \
  '--language[alias for --lang]:lang:(en es hi)' \
  '--display-digits[display-only digits]:mode:(ascii native)' \
  '--web-links[print search URLs locally]' \
  '--short[short-code analysis]' \
  '--help' \
  '--version'
