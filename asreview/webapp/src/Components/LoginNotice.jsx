import {
  CloudOffOutlined,
  InstallDesktopOutlined,
  LockOutlined,
  ScienceOutlined,
} from "@mui/icons-material";
import {
  Box,
  Button,
  CardActions,
  CardContent,
  CardHeader,
  Link,
  Stack,
  Typography,
} from "@mui/material";
import { alpha } from "@mui/material/styles";
import ReactMarkdown from "react-markdown";

import { documentationURL } from "globals.js";

// Shown before signing in when the server sets LOGIN_NOTICE. True shows the
// demo server notice below, a string shows the server's own markdown text.

const STORAGE_KEY = "asreview.loginNoticeAcknowledged";

export const loginNoticeEnabled = () =>
  window.loginNotice === true ||
  (typeof window.loginNotice === "string" && window.loginNotice.length > 0);

// Remembered for the browser tab, so users read it again on their next visit.
export const loginNoticeAcknowledged = () => {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
};

const acknowledgeLoginNotice = () => {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, "true");
  } catch {
    // Storage can be unavailable (private mode); the notice shows again.
  }
};

const ExternalLink = ({ href, children }) => (
  <Link href={href} target="_blank" rel="noopener" color="inherit">
    {children}
  </Link>
);

const demoServerItems = [
  {
    Icon: ScienceOutlined,
    title: "For academic and experimental use",
    text: "Explore ASReview LAB and try screening together with others.",
  },
  {
    Icon: CloudOffOutlined,
    title: "No backups",
    text: "Projects and accounts can be deleted at any time, without notice.",
  },
  {
    Icon: LockOutlined,
    title: "No sensitive data",
    text: "Don't upload confidential or personal data.",
  },
  {
    Icon: InstallDesktopOutlined,
    title: "Doing a real review?",
    text: (
      <>
        <ExternalLink href="https://asreview.ai/download">
          Install ASReview LAB
        </ExternalLink>{" "}
        on your computer or{" "}
        <ExternalLink href={`${documentationURL}server/installation.html`}>
          on your own server
        </ExternalLink>
        .
      </>
    ),
  },
];

const DemoServerNotice = () => (
  <Stack component="ul" spacing={2.5} sx={{ listStyle: "none", m: 0, p: 0 }}>
    {demoServerItems.map(({ Icon, title, text }) => (
      <Stack component="li" direction="row" spacing={2} key={title}>
        <Box
          sx={(theme) => ({
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
            width: 40,
            height: 40,
            borderRadius: "50%",
            color: "secondary.main",
            bgcolor: alpha(theme.palette.secondary.main, 0.14),
          })}
        >
          <Icon fontSize="small" />
        </Box>
        <Box sx={{ minWidth: 0, pt: 0.25 }}>
          <Typography variant="subtitle2" component="p">
            {title}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {text}
          </Typography>
        </Box>
      </Stack>
    ))}
  </Stack>
);

const LoginNotice = ({ onAcknowledge }) => {
  const isCustom = typeof window.loginNotice === "string";

  const handleAcknowledge = () => {
    acknowledgeLoginNotice();
    onAcknowledge();
  };

  return (
    <>
      <CardHeader
        title={isCustom ? "Before you sign in" : "This is a demo server"}
        subheader={isCustom ? null : "Please read this before you sign in."}
        slotProps={{ title: { component: "h1" } }}
      />
      <CardContent sx={{ pt: 1 }}>
        {isCustom ? (
          <Box
            sx={{
              overflowWrap: "anywhere",
              "& > :first-of-type": { mt: 0 },
              "& > :last-child": { mb: 0 },
            }}
          >
            <ReactMarkdown>{window.loginNotice}</ReactMarkdown>
          </Box>
        ) : (
          <DemoServerNotice />
        )}
      </CardContent>
      <CardActions sx={{ p: 2 }}>
        <Button
          id="acknowledge-login-notice"
          variant="contained"
          size="large"
          fullWidth
          onClick={handleAcknowledge}
        >
          I understand
        </Button>
      </CardActions>
    </>
  );
};

export default LoginNotice;
