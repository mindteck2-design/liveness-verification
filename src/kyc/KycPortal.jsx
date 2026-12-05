import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Checkbox,
  Col,
  Descriptions,
  DatePicker,
  Empty,
  Form,
  Flex,
  Image as AntdImage,
  Input,
  Layout,
  Menu,
  Modal,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
  Result,
  Row,
} from "antd";
import {
  AppstoreOutlined,
  LogoutOutlined,
  MenuOutlined,
  PlusOutlined,
  UnorderedListOutlined,
} from "@ant-design/icons";
import {
  createKycCase,
  getKycCase,
  getKycCases,
  getKycDashboard,
  getCurrentUser,
  getLoginInfo,
  hasAccessToken,
  getSession,
  login,
  logout,
  registerUser,
  restartKycLiveness,
  reviewKycCase,
  setAccessToken,
} from "../liveness/api";
import { LivenessVerification } from "../liveness";
import identitySecurityBanner from "./assets/identity-security-banner.jpg";
import "./kyc.css";

const STATUS_LABELS = {
  approved: "Approved",
  liveness_verified: "Liveness complete",
  pending: "In progress",
  manual_review: "Manual review",
  failed: "Liveness failed",
  rejected: "Rejected",
};

const CHART_COLORS = {
  approved: "#52c41a",
  liveness_verified: "#1677ff",
  pending: "#faad14",
  manual_review: "#722ed1",
  failed: "#ff4d4f",
  rejected: "#a8071a",
};
const DEV_ADMIN_CREDENTIALS = { username: "admin", password: "VeriflyDev!2026" };
const Pie = lazy(() =>
  import("@ant-design/plots").then((charts) => ({ default: charts.Pie }))
);
const Column = lazy(() =>
  import("@ant-design/plots").then((charts) => ({ default: charts.Column }))
);

function formatMonth(month) {
  const date = new Date(`${month}-01T00:00:00`);
  return date.toLocaleDateString(undefined, { month: "short", year: "numeric" });
}

function KycStatus({ status }) {
  const colors = {
    approved: "success",
    liveness_verified: "processing",
    pending: "warning",
    manual_review: "purple",
    failed: "error",
    rejected: "error",
  };
  return <Tag color={colors[status]}>{STATUS_LABELS[status] || status}</Tag>;
}

function PageHeader({ title, description, action }) {
  return (
    <Flex align="flex-start" justify="space-between" wrap gap="middle">
      <Flex vertical gap="small">
        <Typography.Title level={4}>{title}</Typography.Title>
        <Typography.Paragraph type="secondary">
          {description}
        </Typography.Paragraph>
      </Flex>
      {action}
    </Flex>
  );
}

function LoginForm({ onLogin, onRegister, busy, error }) {
  const devLogin = import.meta.env.DEV
    ? DEV_ADMIN_CREDENTIALS
    : null;
  const [registering, setRegistering] = useState(false);
  const [form] = Form.useForm();
  const [loginDefaults, setLoginDefaults] = useState(
    devLogin || { username: "admin", password: "" }
  );
  const [loginInfoError, setLoginInfoError] = useState("");
  const visibleError = error || loginInfoError;
  useEffect(() => {
    let active = true;
    getLoginInfo()
      .then((info) => {
        if (active) {
          const defaults = {
            username: info.admin_username || devLogin?.username || "admin",
            password: info.admin_password || "",
          };
          setLoginDefaults(defaults);
          form.setFieldsValue({
            ...defaults,
          });
          setLoginInfoError("");
        }
      })
      .catch((requestError) => {
        if (active) {
          setLoginInfoError(
            requestError.message || "Cannot load sign-in settings. Start the backend and try again."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [devLogin, form]);

  const submit = (values) => {
    if (registering) {
      onRegister(
        values.username.trim(),
        values.password,
        values.password_confirmation
      );
      return;
    }
    onLogin(values.username.trim(), values.password);
  };

  return (
    <Layout className="kyc-login-layout">
      <Row align="middle" justify="center" className="kyc-login-row">
        <Col xs={24} className="kyc-login-shell">
          <Card className="kyc-login-card">
            <Row align="stretch" gutter={0}>
              <Col xs={24} md={14}>
                <Flex vertical gap="middle" className="kyc-login-form-panel">
                  <Space>
                    <Avatar shape="square" size="large">V</Avatar>
                    <Typography.Text strong>VERIFLY KYC</Typography.Text>
                  </Space>
                  <div>
                    <Typography.Title level={3}>
                      {registering ? "Create your account" : "Welcome back"}
                    </Typography.Title>
                    <Typography.Paragraph type="secondary">
                      {registering
                        ? "Register a user account to manage your own KYC cases."
                        : "Sign in to continue to your KYC workspace."}
                    </Typography.Paragraph>
                  </div>
                  {visibleError && <Alert type="error" showIcon title={visibleError} />}
                  <Form
                    form={form}
                    layout="vertical"
                    onFinish={submit}
                    initialValues={loginDefaults}
                  >
                    <Form.Item
                      name="username"
                      label="Username"
                      rules={[
                        { required: true, message: "Enter your username" },
                        ...(registering ? [{ min: 3, message: "Use at least 3 characters" }] : []),
                      ]}
                    >
                      <Input size="large" autoComplete="username" maxLength={80} autoFocus />
                    </Form.Item>
                    <Form.Item
                      name="password"
                      label={registering ? "Password (12 characters minimum)" : "Password"}
                      rules={[
                        { required: true, message: "Enter your password" },
                        ...(registering
                          ? [{ min: 12, message: "Use at least 12 characters" }]
                          : []),
                      ]}
                    >
                      <Input.Password
                        size="large"
                        autoComplete={registering ? "new-password" : "current-password"}
                        maxLength={256}
                      />
                    </Form.Item>
                    {registering && (
                      <Form.Item
                        name="password_confirmation"
                        label="Confirm password"
                        dependencies={["password"]}
                        rules={[
                          { required: true, message: "Confirm your password" },
                          ({ getFieldValue }) => ({
                            validator(_, value) {
                              return !value || getFieldValue("password") === value
                                ? Promise.resolve()
                                : Promise.reject(new Error("Passwords do not match"));
                            },
                          }),
                        ]}
                      >
                        <Input.Password size="large" autoComplete="new-password" maxLength={256} />
                      </Form.Item>
                    )}
                    <Form.Item>
                      <Button type="primary" size="large" htmlType="submit" block loading={busy}>
                        {busy ? (registering ? "Creating account…" : "Signing in…") : registering ? "Create user account" : "Sign in"}
                      </Button>
                    </Form.Item>
                    <Button
                      type="link"
                      onClick={() => {
                        const nextRegistering = !registering;
                        setRegistering(nextRegistering);
                        form.setFieldsValue({
                          username: nextRegistering ? "" : loginDefaults.username,
                          password: nextRegistering ? "" : loginDefaults.password,
                          password_confirmation: "",
                        });
                      }}
                    >
                      {registering ? "Already registered? Sign in" : "New user? Create an account"}
                    </Button>
                  </Form>
                </Flex>
              </Col>
              <Col xs={24} md={10}>
                <Card
                  className="kyc-login-promo"
                  type="inner"
                  cover={<AntdImage src={identitySecurityBanner} alt="Abstract digital identity security network" width="100%" preview={false} />}
                >
                  <Typography.Text type="secondary">VERIFICATION, WITH CARE</Typography.Text>
                  <Typography.Title level={2}>Support at every step.</Typography.Title>
                  <Typography.Paragraph>
                    Clear guidance for a more comfortable KYC experience.
                  </Typography.Paragraph>
                </Card>
              </Col>
            </Row>
          </Card>
        </Col>
      </Row>
    </Layout>
  );
}

function KycRegistration({ onCreated, busy, setBusy, setError }) {
  const [assisted, setAssisted] = useState(false);
  const submit = async (values) => {
    setBusy(true);
    setError("");
    try {
      const created = await createKycCase({
        customer_id: values.customer_id.trim(),
        customer_name: values.customer_name.trim(),
        date_of_birth: values.date_of_birth.format("YYYY-MM-DD"),
        mobile_number: values.mobile_number.trim(),
        kyc_reference: values.kyc_reference.trim(),
        consent: values.consent,
        assisted,
        assisted_by: assisted ? values.assisted_by.trim() : "",
      });
      onCreated(created);
    } catch (requestError) {
      setError(requestError.message || "Could not create the KYC case.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Start a KYC verification"
        description="Enter the customer's details, record consent, then continue directly to the liveness check."
      />
      <Form layout="vertical" onFinish={submit}>
        <Card title={<Space><Typography.Text type="secondary">1</Typography.Text><span>Customer details</span></Space>}>
          <Typography.Paragraph type="secondary">
            Liveness will be created as part of this KYC case.
          </Typography.Paragraph>
          <Row gutter={[16, 0]}>
            <Col xs={24} md={12}>
              <Form.Item name="customer_id" label="Customer ID" rules={[{ required: true }]}>
                <Input size="large" maxLength={80} autoComplete="off" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="kyc_reference" label="KYC reference" rules={[{ required: true }]}>
                <Input size="large" maxLength={100} autoComplete="off" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="customer_name" label="Full name" rules={[{ required: true }]}>
                <Input size="large" maxLength={160} autoComplete="name" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="date_of_birth" label="Date of birth" rules={[{ required: true }]}>
                <DatePicker
                  size="large"
                  style={{ width: "100%" }}
                  format="DD-MM-YYYY"
                  placeholder="DD-MM-YYYY"
                />
              </Form.Item>
            </Col>
            <Col span={24}>
              <Form.Item
                name="mobile_number"
                label="Mobile number"
                rules={[
                  { required: true },
                  { min: 6, message: "Enter at least 6 characters" },
                ]}
              >
                <Input size="large" type="tel" maxLength={32} autoComplete="tel" />
              </Form.Item>
            </Col>
            <Col span={24}>
              <Form.Item>
                <Checkbox
                  checked={assisted}
                  onChange={(event) => setAssisted(event.target.checked)}
                >
                  An operator is assisting the customer
                </Checkbox>
              </Form.Item>
            </Col>
            {assisted && (
              <Col span={24}>
                <Form.Item
                  name="assisted_by"
                  label="Assisting operator name / ID"
                  rules={[{ required: true }]}
                >
                  <Input size="large" maxLength={120} />
                </Form.Item>
              </Col>
            )}
          </Row>
          <Form.Item
            name="consent"
            valuePropName="checked"
            rules={[
              {
                validator: (_, value) =>
                  value
                    ? Promise.resolve()
                    : Promise.reject(new Error("Customer consent is required")),
              },
            ]}
          >
            <Checkbox>
              I have explained the liveness check and received the customer's consent
              to process the information needed for this KYC case.
            </Checkbox>
          </Form.Item>
          <Alert
            type="warning"
            showIcon
            title="Privacy notice"
            description="This prototype stores registration details in the configured application database. Do not enter real customer information until approved storage, access controls, retention, and privacy notices are configured."
          />
          <Form.Item>
            <Button type="primary" size="large" htmlType="submit" loading={busy}>
              {busy ? "Creating case…" : "Continue to liveness"}
            </Button>
          </Form.Item>
        </Card>
      </Form>
    </>
  );
}

function Dashboard({ data, onViewCases }) {
  const distribution = data?.distribution || [];
  const total = distribution.reduce((sum, item) => sum + item.count, 0);
  const monthly = data?.monthly || [];
  const chartStatuses = [
    "approved",
    "liveness_verified",
    "pending",
    "manual_review",
    "failed",
    "rejected",
  ];
  const distributionChartData = distribution
    .filter((item) => item.count > 0)
    .map((item) => ({
      status: STATUS_LABELS[item.status] || item.status,
      count: item.count,
    }));
  const monthlyChartData = monthly.flatMap((month) =>
    chartStatuses
      .filter((status) => month[status] > 0)
      .map((status) => ({
        month: formatMonth(month.month),
        status: STATUS_LABELS[status] || status,
        count: month[status],
      }))
  );
  const pieConfig = {
    data: distributionChartData,
    angleField: "count",
    colorField: "status",
    color: chartStatuses.map((status) => CHART_COLORS[status]),
    innerRadius: 0.68,
    height: 220,
    legend: { position: "right" },
    label: false,
    tooltip: { title: "status", items: [{ field: "count", name: "Cases" }] },
    autoFit: true,
  };
  const columnConfig = {
    data: monthlyChartData,
    xField: "month",
    yField: "count",
    colorField: "status",
    color: chartStatuses.map((status) => CHART_COLORS[status]),
    isStack: true,
    height: 240,
    legend: { position: "top" },
    axis: {
      x: { labelAutoRotate: true },
      y: { title: false },
    },
    tooltip: { shared: true },
    autoFit: true,
  };

  return (
    <>
      <Row gutter={[12, 12]}>
        <Col xs={12} xl={6}>
          <Card size="small">
            <Statistic title="Total KYC requests" value={data?.total ?? "—"} />
            <Typography.Text type="secondary">Cases registered</Typography.Text>
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card size="small">
            <Statistic title="Final approvals" value={data?.verified ?? "—"} />
            <Typography.Text type="secondary">{data?.success_rate ?? 0}% approval rate</Typography.Text>
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card size="small">
            <Statistic title="Pending action" value={data?.pending ?? "—"} />
            <Typography.Text type="secondary">{data?.liveness_verified ?? 0} liveness checks complete</Typography.Text>
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card size="small">
            <Statistic title="Failed / exceptions" value={(data?.failed ?? 0) + (data?.manual_review ?? 0)} />
            <Typography.Text type="secondary">{data?.manual_review ?? 0} require manual review</Typography.Text>
          </Card>
        </Col>
      </Row>

      <Row gutter={[12, 12]}>
        <Col xs={24} lg={6}>
          <Card
            size="small"
            title="Case distribution"
            extra={<Typography.Text type="secondary">Current workflow status</Typography.Text>}
          >
            {total > 0 ? (
              <Suspense fallback={<Spin size="small" />}>
                <Pie {...pieConfig} />
              </Suspense>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No KYC cases to chart" />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={18}>
          <Card
            size="small"
            title="Monthly KYC activity"
            extra={<Typography.Text type="secondary">New cases by outcome</Typography.Text>}
          >
            {monthlyChartData.length ? (
              <Suspense fallback={<Spin size="small" />}>
                <div style={{ width: "100%", minWidth: 0 }}>
                  <Column {...columnConfig} />
                </div>
              </Suspense>
            ) : (
              <Typography.Paragraph type="secondary">
                Monthly activity will appear as cases are registered.
              </Typography.Paragraph>
            )}
          </Card>
        </Col>
      </Row>
      <Card
        size="small"
        title="Recent KYC cases"
        extra={<Button type="link" size="small" onClick={onViewCases}>View all cases</Button>}
      >
        <CaseTable cases={data?.recent_cases || []} />
      </Card>
    </>
  );
}

function CaseTable({
  cases,
  onReview,
  onResume,
  onViewResult,
  allowManualRestart = false,
}) {
  const [searchText, setSearchText] = useState("");
  const filteredCases = useMemo(() => {
    const query = searchText.trim().toLowerCase();
    if (!query) return cases;
    return cases.filter((item) => {
      const searchableText = [
        item.customer_name,
        item.customer_id,
        item.kyc_reference,
        item.created_at,
        item.liveness_status,
        STATUS_LABELS[item.liveness_status],
        item.status,
        STATUS_LABELS[item.status],
      ].join(" ").toLowerCase();
      return searchableText.includes(query);
    });
  }, [cases, searchText]);

  const columns = [
    {
      title: "Customer / KYC reference",
      key: "customer",
      render: (_, item) => (
        <Space orientation="vertical" size={0}>
          <Typography.Text strong>{item.customer_name}</Typography.Text>
          <Typography.Text type="secondary">
            {item.customer_id} · {item.kyc_reference}
          </Typography.Text>
          {item.is_demo && <Tag color="gold">Synthetic demo record</Tag>}
        </Space>
      ),
    },
    {
      title: "Created",
      dataIndex: "created_at",
      width: 130,
      render: (value) => new Date(value).toLocaleDateString(),
    },
    {
      title: "Liveness",
      dataIndex: "liveness_status",
      width: 150,
      render: (value) => STATUS_LABELS[value] || value,
    },
    {
      title: "Case status",
      dataIndex: "status",
      width: 150,
      render: (value) => <KycStatus status={value} />,
    },
  ];

  if (onResume || onViewResult) {
    columns.push({
      title: "Next step",
      key: "next-step",
      width: 150,
      render: (_, item) => {
        if (item.status === "liveness_verified" && onViewResult) {
          return <Button size="small" onClick={() => onViewResult(item)}>View result</Button>;
        }
        if (
          item.status === "manual_review" &&
          !["confirmed", "captured", "verified"].includes(item.liveness_status) &&
          allowManualRestart &&
          onResume
        ) {
          return <Button size="small" onClick={() => onResume(item)}>Restart liveness</Button>;
        }
        if (["pending", "failed"].includes(item.status) && onResume) {
          return <Button size="small" onClick={() => onResume(item)}>Continue</Button>;
        }
        return <Typography.Text type="secondary">—</Typography.Text>;
      },
    });
  }
  if (onReview) {
    columns.push({
      title: "Review",
      key: "review",
      width: 100,
      render: (_, item) =>
        ["approved", "rejected"].includes(item.status) ? (
          <Typography.Text type="secondary">Final</Typography.Text>
        ) : (
          <Button size="small" onClick={() => onReview(item)}>Review</Button>
        ),
    });
  }

  return (
    <Table
      rowKey="case_id"
      size="small"
      columns={columns}
      dataSource={filteredCases}
      title={() => (
        <Flex justify="flex-end">
          <Input.Search
            aria-label="Search all KYC cases"
            placeholder="Search all cases"
            allowClear
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
          />
        </Flex>
      )}
      pagination={{
        defaultPageSize: 10,
        pageSizeOptions: ["10", "20", "50"],
        showSizeChanger: true,
        showTotal: (total, range) => `${range[0]}-${range[1]} of ${total} cases`,
      }}
      scroll={{ x: "max-content" }}
      locale={{
        emptyText: (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={searchText ? "No cases match your search" : "No KYC cases yet"}
          />
        ),
      }}
    />
  );
}

function ReviewForm({ item, onCancel, onReviewed, setError }) {
  const [busy, setBusy] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const [form] = Form.useForm();
  const decision = Form.useWatch("status", form) || "manual_review";

  const submit = async (values) => {
    setBusy(true);
    setReviewError("");
    setError("");
    try {
      await reviewKycCase(item.case_id, {
        status: values.status,
        reason: values.reason.trim(),
        notes: (values.notes || "").trim(),
      });
      onReviewed();
    } catch (requestError) {
      const message = requestError.message || "Could not save this review.";
      setReviewError(message);
      setError(message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Form
      form={form}
      layout="vertical"
      initialValues={{ status: "manual_review" }}
      onFinish={submit}
    >
      <Flex vertical gap="middle">
      {reviewError && <Alert type="error" showIcon title={reviewError} />}
      <Alert
        type="warning"
        showIcon
        title="Liveness is not identity proof"
        description="Approve only after independently completing the authorized identity/document checks. The review is recorded against the signed-in admin account."
      />
      <Row gutter={[16, 0]}>
        <Col xs={24} md={12}>
          <Form.Item name="status" label="Decision">
            <Select
              options={[
                { value: "manual_review", label: "Send to manual review" },
                {
                  value: "approved",
                  label: "Approve KYC after independent checks",
                  disabled: !["confirmed", "captured", "verified"].includes(item.liveness_status),
                },
                { value: "rejected", label: "Reject KYC" },
              ]}
            />
          </Form.Item>
        </Col>
        <Col span={24}>
          <Form.Item
            name="reason"
            label="Reason"
            rules={[{ required: true }]}
          >
            <Input maxLength={120} />
          </Form.Item>
        </Col>
        <Col span={24}>
          <Form.Item
            name="notes"
            label={`Review notes${decision === "approved" ? " (required for approval)" : ""}`}
            rules={[
              {
                required: decision === "approved",
                message: "Review notes are required for approval",
              },
            ]}
          >
            <Input.TextArea rows={3} maxLength={2000} />
          </Form.Item>
        </Col>
      </Row>
      <Flex justify="flex-end" wrap gap="small">
        <Button htmlType="button" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="primary" htmlType="submit" loading={busy}>
          {busy ? "Saving…" : "Save review"}
        </Button>
      </Flex>
      </Flex>
    </Form>
  );
}

export default function KycPortal() {
  const [page, setPage] = useState("login");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [currentUser, setCurrentUser] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [cases, setCases] = useState([]);
  const [activeCase, setActiveCase] = useState(null);
  const [initialSession, setInitialSession] = useState(null);
  const [selectedReview, setSelectedReview] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [authLoading, setAuthLoading] = useState(() => hasAccessToken());

  const loadData = useCallback(
    async (role) => {
      const [nextCases, nextDashboard] = await Promise.all([
        getKycCases({ limit: 100 }),
        role === "admin" ? getKycDashboard() : Promise.resolve(null),
      ]);
      return [nextDashboard, nextCases];
    },
    []
  );

  const refresh = useCallback(async (role) => {
    if (!role) return;
    setLoading(true);
    setError("");
    try {
      const [nextDashboard, nextCases] = await loadData(role);
      setDashboard(nextDashboard);
      setCases(nextCases);
    } catch (requestError) {
      setError(requestError.message || "Could not load KYC data.");
    } finally {
      setLoading(false);
    }
  }, [loadData]);

  useEffect(() => {
    let active = true;
    if (!hasAccessToken()) {
      return () => {
        active = false;
      };
    }
    getCurrentUser()
      .then(async (user) => {
        if (!active) return;
        setCurrentUser(user);
        setPage(user.role === "admin" ? "dashboard" : "cases");
        setLoading(true);
        try {
          const [nextDashboard, nextCases] = await loadData(user.role);
          if (!active) return;
          setDashboard(nextDashboard);
          setCases(nextCases);
        } catch (requestError) {
          if (active) setError(requestError.message || "Could not load KYC data.");
        } finally {
          if (active) setLoading(false);
        }
      })
      .catch((requestError) => {
        setAccessToken("");
        if (active) setError(requestError.message || "Your session has expired. Sign in again.");
      })
      .finally(() => {
        if (active) setAuthLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadData]);

  const signIn = async (username, password) => {
    setBusy(true);
    setError("");
    try {
      const user = await login(username, password);
      setCurrentUser(user);
      setPage(user.role === "admin" ? "dashboard" : "cases");
      await refresh(user.role);
    } catch (requestError) {
      setError(requestError.message || "Could not sign in.");
    } finally {
      setBusy(false);
    }
  };

  const signUp = async (username, password, passwordConfirmation) => {
    setBusy(true);
    setError("");
    try {
      const user = await registerUser(username, password, passwordConfirmation);
      setCurrentUser(user);
      setPage("cases");
      await refresh(user.role);
    } catch (requestError) {
      setError(requestError.message || "Could not create your account.");
    } finally {
      setBusy(false);
    }
  };

  const signOut = async () => {
    setError("");
    try {
      await logout();
    } catch (requestError) {
      setError(requestError.message || "Could not end the server session.");
    } finally {
      setCurrentUser(null);
      setDashboard(null);
      setCases([]);
      setActiveCase(null);
      setInitialSession(null);
      setSelectedReview(null);
      setPage("login");
    }
  };

  const beginCase = async (created) => {
    setActiveCase(created.case);
    setInitialSession(created.session);
    setPage("liveness");
    setNotice("");
  };

  const completeLiveness = async () => {
    if (!activeCase) return;
    setBusy(true);
    try {
      const updatedCase = await getKycCase(activeCase.case_id);
      setActiveCase(updatedCase);
      await refresh(currentUser.role);
      setPage("result");
    } catch (requestError) {
      setError(requestError.message || "Could not load the KYC result.");
    } finally {
      setBusy(false);
    }
  };

  const resumeCase = async (item) => {
    setError("");
    try {
      const currentCase = await getKycCase(item.case_id);
      setActiveCase(currentCase);
      if (currentCase.status === "liveness_verified") {
        setPage("result");
        return;
      }
      if (currentCase.status === "manual_review") {
        const restarted = await restartKycLiveness(currentCase.case_id);
        setActiveCase(restarted.case);
        setInitialSession(restarted.session);
        setPage("liveness");
        return;
      }
      const currentSession = await getSession(currentCase.liveness_session_id);
      setInitialSession(currentSession);
      setPage("liveness");
    } catch (requestError) {
      setError(requestError.message || "Could not resume this KYC case.");
    }
  };

  const viewCaseResult = (item) => {
    setActiveCase(item);
    setPage("result");
  };

  const reviewSelected = (item) => {
    setSelectedReview(item);
    setNotice("");
    setError("");
  };

  const afterReview = async () => {
    setSelectedReview(null);
    setNotice("KYC case review saved.");
    await refresh(currentUser?.role);
  };

  const openNewCase = () => {
    setError("");
    setNotice("");
    setPage("register");
  };

  if (page === "liveness" && initialSession) {
    return (
      <LivenessVerification
        initialSession={initialSession}
        caseReference={activeCase?.kyc_reference}
        customerName={activeCase?.customer_name}
        assistedBy={activeCase?.assisted_by}
        onExit={() => {
          setPage(currentUser?.role === "admin" ? "dashboard" : "cases");
          void refresh(currentUser?.role);
        }}
        onComplete={completeLiveness}
      />
    );
  }

  if (page === "result" && activeCase) {
    const livenessPassed = ["verified", "captured", "confirmed"].includes(
      activeCase.liveness_status
    );
    return (
      <Layout style={{ minHeight: "100vh", padding: 24 }}>
        <Card size="small">
          <Result
            status={livenessPassed ? "success" : "warning"}
            title={livenessPassed ? "Liveness check complete" : "Liveness needs review"}
            subTitle={
              <>
                KYC case {activeCase.kyc_reference}.{" "}
                {livenessPassed
                  ? "Liveness passed; this does not by itself establish the customer's identity or complete KYC."
                  : "An authorized officer can review the case and determine the next step."}
              </>
            }
            extra={[
              <Button
                key="return"
                type="primary"
                onClick={() => {
                  setPage(currentUser?.role === "admin" ? "dashboard" : "cases");
                  void refresh(currentUser?.role);
                }}
              >
                {currentUser?.role === "admin" ? "Return to dashboard" : "Return to my cases"}
              </Button>,
              <Button key="new-case" onClick={openNewCase}>
                Start another KYC
              </Button>,
            ]}
          >
            <Descriptions size="small" bordered column={1}>
              <Descriptions.Item label="Customer">{activeCase.customer_name}</Descriptions.Item>
              <Descriptions.Item label="Customer ID">{activeCase.customer_id}</Descriptions.Item>
              <Descriptions.Item label="Liveness status">
                {STATUS_LABELS[activeCase.liveness_status] || activeCase.liveness_status}
              </Descriptions.Item>
              <Descriptions.Item label="KYC case status">
                {STATUS_LABELS[activeCase.status] || activeCase.status}
              </Descriptions.Item>
            </Descriptions>
          </Result>
        </Card>
      </Layout>
    );
  }

  if (authLoading) {
    return <Layout style={{ minHeight: "100vh" }}><Spin description="Checking sign-in…" /></Layout>;
  }

  if (!currentUser) {
    return <LoginForm onLogin={signIn} onRegister={signUp} busy={busy} error={error} />;
  }

  return (
    <Layout hasSider style={{ minHeight: "100vh" }}>
      <Layout.Sider
        width={208}
        theme="light"
        breakpoint="lg"
        collapsedWidth={0}
        collapsible
        collapsed={sidebarCollapsed}
        trigger={null}
        onCollapse={(collapsed) => setSidebarCollapsed(collapsed)}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            boxSizing: "border-box",
            height: 32,
            marginBottom: 8,
            paddingInline: 20,
            paddingTop: 8,
          }}
        >
          <Avatar shape="square" size="small">V</Avatar>
          <Typography.Text strong>Verifly</Typography.Text>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[page]}
          items={[
            ...(currentUser.role === "admin"
              ? [{ key: "dashboard", icon: <AppstoreOutlined />, label: "Overview" }]
              : []),
            { key: "register", icon: <PlusOutlined />, label: "New KYC case" },
            {
              key: "cases",
              icon: <UnorderedListOutlined />,
              label: currentUser.role === "admin" ? "All cases" : "My KYC cases",
            },
            { key: "logout", icon: <LogoutOutlined />, label: "Log out", danger: true },
          ]}
          onClick={({ key }) => {
            if (key === "logout") {
              void signOut();
              return;
            }
            if (key === "register") openNewCase();
            else setPage(key);
            if (window.matchMedia("(max-width: 991px)").matches) {
              setSidebarCollapsed(true);
            }
          }}
        />
      </Layout.Sider>

      <Layout>
        <Layout.Header style={{ padding: 0 }}>
          <Flex justify="space-between" align="center">
            <Space>
              <Button
                aria-label={sidebarCollapsed ? "Open navigation" : "Collapse navigation"}
                icon={<MenuOutlined />}
                onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
              />
              <Space size="small">
                <Avatar size="small">{currentUser.username.slice(0, 1).toUpperCase()}</Avatar>
                <Tag color="blue">
                  {currentUser.username} · {currentUser.role === "admin" ? "Admin" : "User"}
                </Tag>
              </Space>
            </Space>
            <Button size="large" onClick={signOut}>Log out</Button>
          </Flex>
        </Layout.Header>
        <Layout.Content style={{ padding: 24 }}>
          <Flex vertical gap="middle">
          {error && <Alert type="error" showIcon title={error} />}
          {notice && <Alert type="success" showIcon title={notice} />}
          {page === "register" && (
            <KycRegistration
              onCreated={beginCase}
              busy={busy}
              setBusy={setBusy}
              setError={setError}
            />
          )}
          {page === "dashboard" && currentUser.role === "admin" && (
            loading && !dashboard ? (
              <Flex justify="center"><Spin description="Loading KYC dashboard…" /></Flex>
            ) : (
              <Dashboard
                data={dashboard}
                onViewCases={() => setPage("cases")}
              />
            )
          )}
          {page === "cases" && (
            <Flex vertical gap="middle">
              <PageHeader
                title={currentUser.role === "admin" ? "All KYC cases" : "My KYC cases"}
                description={currentUser.role === "admin"
                ? "Review liveness outcomes and route exceptions for authorized identity checks."
                : "Continue a verification or check the current status of your KYC cases."}
                action={
                <Button type="primary" size="large" icon={<PlusOutlined />} onClick={openNewCase}>
                  New KYC case
                </Button>
                }
              />
              {loading && !cases.length ? (
                <Flex justify="center"><Spin description="Loading KYC cases…" /></Flex>
              ) : (
                <Card size="small">
                  <CaseTable
                    cases={cases}
                    onReview={currentUser.role === "admin" ? reviewSelected : undefined}
                    onResume={resumeCase}
                    onViewResult={viewCaseResult}
                    allowManualRestart={currentUser.role === "admin"}
                  />
                </Card>
              )}
              {selectedReview && (
                <Modal
                  title={`Review ${selectedReview.customer_name}`}
                  open
                  centered
                  width={560}
                  footer={null}
                  maskClosable={false}
                  onCancel={() => setSelectedReview(null)}
                  destroyOnHidden
                >
                  <ReviewForm
                    item={selectedReview}
                    onCancel={() => setSelectedReview(null)}
                    onReviewed={afterReview}
                    setError={setError}
                  />
                </Modal>
              )}
            </Flex>
          )}
          </Flex>
        </Layout.Content>
      </Layout>
    </Layout>
  );
}
