import { useState, useEffect } from 'react';
import { pipeline } from '@huggingface/transformers';

export default function GenAI() {
  const [generator, setGenerator] = useState(null);
  const [input, setInput] = useState('');
  const [output, setOutput] = useState('');
  const [status, setStatus] = useState('Loading model...');

  useEffect(() => {
    async function initModel() {
      try {
        // Small browser-friendly model
        const pipe = await pipeline(
          'text-generation',
          'Xenova/TinyLlama-1.1B-Chat-v1.0'
        );

        setGenerator(() => pipe);
        setStatus('Ready!');
      } catch (error) {
        console.error(error);
        setStatus('Failed to load model');
      }
    }

    initModel();
  }, []);

  const handleGenerate = async () => {
    if (!generator || !input.trim()) return;

    try {
      setStatus('Generating locally...');

      const result = await generator(input, {
        max_new_tokens: 50,
        temperature: 0.7,
      });
      console.log("result", result);
      

      setOutput(result[0].generated_text);
      setStatus('Ready!');
    } catch (err) {
      console.error(err);
      setStatus('Generation failed');
    }
  };

  return (
    <div
      style={{
        padding: '20px',
        fontFamily: 'sans-serif',
        maxWidth: '700px',
      }}
    >
      <h2>Client-side AI</h2>

      <p>
        <strong>Status:</strong> {status}
      </p>

      <textarea
        rows={5}
        style={{
          width: '100%',
          padding: '10px',
          marginBottom: '12px',
        }}
        placeholder="Enter prompt..."
        value={input}
        onChange={(e) => setInput(e.target.value)}
      />

      <button
        onClick={handleGenerate}
        disabled={!generator}
        style={{
          padding: '10px 18px',
          cursor: 'pointer',
        }}
      >
        Generate
      </button>

      {output && (
        <div
          style={{
            marginTop: '20px',
            padding: '16px',
            background: '#f5f5f5',
            borderRadius: '8px',
          }}
        >
          <h3>Output</h3>
          <p style={{ whiteSpace: 'pre-wrap' }}>
            {output}
          </p>
        </div>
      )}
    </div>
  );
}