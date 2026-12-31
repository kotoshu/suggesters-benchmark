# frozen_string_literal: true

# Suggestion-lane adapter for benchmark.py: read one word per line on
# stdin and print one JSON object per line mapping the word to its
# ranked suggestions.
#
#   BENCH_LANG=en ruby bench_kotoshu.rb < words.txt
#
# Needs the kotoshu gem (`gem install kotoshu`) with the language set up
# (`kotoshu setup <lang>`). Suggestions come from Kotoshu.suggest, the
# Ruby ranking pipeline the gem serves.

require "json"
require "kotoshu"

lang = ENV.fetch("BENCH_LANG", "en")
$stdout.sync = true

STDIN.each_line do |line|
  word = line.chomp
  next if word.empty?

  set = Kotoshu.suggest(word, language: lang)
  sugs = set.map(&:word).compact
  puts JSON.generate({ word => sugs })
end
