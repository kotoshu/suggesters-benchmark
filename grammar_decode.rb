# frozen_string_literal: true

# Decode a sentence-per-line file with a kotoshu grammar model.
#
#   gem install kotoshu onnxruntime
#   ROUNDS=4 MIN_CONFIDENCE=0.0 ruby grammar_decode.rb MODEL_DIR IN.txt OUT.txt
#
# MODEL_DIR holds the files fetched from a kotoshu/grammar-<lang> model
# repository (gec-tagger.int8.onnx, labels.json, tokenizer files,
# serving.json). IN.txt is one whitespace-tokenized sentence per line;
# OUT.txt receives the corrected sentences in the same order.
#
# This mirrors the gem's serving path: Kotoshu::Grammar::Tagger.from_dir
# and GectorDecoder (iterative GECToR-style decoding). MIN_CONFIDENCE is
# the label confidence floor; when it is unset the artifact's serving.json
# min_confidence applies. ROUNDS defaults to 4.
#
# TIMINGS_OUT, when set, receives one decode wall time in milliseconds
# per sentence (excluding model load), in input order.
#
# ACCEPT_HEAD=0 disables a sentence-level accept head enabled in the
# artifact's serving.json (the gate protocol decodes the tagger alone);
# unset defers to serving.json.

model_dir, input, output = ARGV
abort "usage: grammar_decode.rb MODEL_DIR IN.txt OUT.txt" unless model_dir && input && output

require "kotoshu"

rounds = (ENV["ROUNDS"] || "4").to_i
min_confidence = ENV["MIN_CONFIDENCE"]&.to_f
accept_head = ENV["ACCEPT_HEAD"] == "0" ? false : nil

tagger = Kotoshu::Grammar::Tagger.from_dir(model_dir)
decoder = Kotoshu::Grammar::GectorDecoder.new(
  tagger: tagger, rounds: rounds, min_confidence: min_confidence,
  accept_head: accept_head
)

timings = ENV["TIMINGS_OUT"] ? File.open(ENV["TIMINGS_OUT"], "w") : nil
File.open(output, "w") do |out|
  File.foreach(input) do |line|
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    corrected = decoder.correct(line.chomp.split)[:corrected].join(" ")
    ms = (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000.0
    timings&.puts(ms.round(2))
    out.puts corrected
  end
end
timings&.close

warn "decoded #{File.readlines(input).length} sentences -> #{output}"
