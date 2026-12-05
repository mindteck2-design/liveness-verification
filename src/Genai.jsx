import { useEffect, useState } from "react";
import { pipeline } from "@huggingface/transformers";
import { Alert, Button, Card, Form, Input, Space, Spin, Typography } from "antd";

export default function GenAI() {
  const [generator, setGenerator] = useState(null);
  const [output, setOutput] = useState("");
  const [status, setStatus] = useState("Loading model...");

  useEffect(() => {
    let active = true;

    async function initModel() {
      try {
        const pipe = await pipeline(
          "text-generation",
          "Xenova/TinyLlama-1.1B-Chat-v1.0"
        );

        if (active) {
          setGenerator(() => pipe);
          setStatus("Ready!");
        }
      } catch (error) {
        console.error(error);
        if (active) setStatus("Failed to load model");
      }
    }

    initModel();
    return () => {
      active = false;
    };
  }, []);

  const handleGenerate = async ({ prompt }) => {
    if (!generator) return;

    try {
      setStatus("Generating locally...");
      const result = await generator(prompt, {
        max_new_tokens: 50,
        temperature: 0.7,
      });
      setOutput(result[0].generated_text);
      setStatus("Ready!");
    } catch (error) {
      console.error(error);
      setStatus("Generation failed");
    }
  };

  const isError = status === "Failed to load model" || status === "Generation failed";

  return (
    <Card title="Client-side AI">
      <Space orientation="vertical" size="middle">
        <Alert
          type={isError ? "error" : status === "Ready!" ? "success" : "info"}
          showIcon
          title={status}
          description={status === "Loading model..." ? <Spin size="small" /> : undefined}
        />
        <Form layout="vertical" onFinish={handleGenerate}>
          <Form.Item
            name="prompt"
            rules={[{ required: true, whitespace: true, message: "Enter a prompt to continue" }]}
          >
            <Input.TextArea
              rows={5}
              maxLength={4000}
              showCount
              placeholder="Enter prompt..."
            />
          </Form.Item>
          <Button
            type="primary"
            htmlType="submit"
            loading={status === "Generating locally..."}
            disabled={!generator}
          >
            Generate
          </Button>
        </Form>
        {output && (
          <Card type="inner" title="Output">
            <Typography.Paragraph>
              {output}
            </Typography.Paragraph>
          </Card>
        )}
      </Space>
    </Card>
  );
}
