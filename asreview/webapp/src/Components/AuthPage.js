import {
  Box,
  Card,
  Fade,
  Grid2 as Grid,
  CardContent,
  Alert,
  Typography,
} from "@mui/material";
import * as React from "react";
import ReactMarkdown from "react-markdown";

import {
  ConfirmAccount,
  ForgotPassword,
  HelpPrivacyTermsButton,
  LoginNotice,
  ResetPassword,
  SignInForm,
  SignUpForm,
} from "Components";
import {
  loginNoticeAcknowledged,
  loginNoticeEnabled,
} from "Components/LoginNotice";
import { WordMark } from "icons/WordMark";

const AuthPage = ({
  signIn = false,
  signUp = false,
  forgotPassword = false,
  resetPassword = false,
  confirmAccount = false,
}) => {
  const [noticeAcknowledged, setNoticeAcknowledged] = React.useState(
    loginNoticeAcknowledged,
  );
  const showLoginNotice =
    (signIn || signUp) && loginNoticeEnabled() && !noticeAcknowledged;

  return (
    <Grid
      container
      maxWidth="lg"
      justifyContent="center"
      sx={{
        minHeight: "100vh",
        margin: "0 auto", // Center horizontally
        alignItems: "center", // Center vertically
        padding: 2,
      }}
    >
      <Grid
        justifyContent={"center"}
        justifyItems={"center"}
        size={{
          xs: 12,
          md: "auto",
        }}
      >
        <Fade in timeout={300}>
          <Box sx={{ width: { xs: "100%", sm: "400px" } }}>
            <Box
              sx={{
                display: { xs: "block", md: "none" },
                width: 200,
                height: 50,
                mx: "auto",
                mb: 1,
              }}
            >
              <WordMark role="img" aria-label="ASReview LAB" />
            </Box>
            <Card>
              {showLoginNotice ? (
                <LoginNotice
                  onAcknowledge={() => setNoticeAcknowledged(true)}
                />
              ) : (
                <Fade in timeout={300}>
                  <Box>
                    {typeof window.loginInfo === "string" &&
                      window.loginInfo.length > 0 && (
                        <CardContent>
                          <Alert
                            severity="info"
                            color="secondary"
                            sx={{
                              alignItems: "flex-start",
                              "& .MuiAlert-icon": {
                                marginTop: "0px",
                              },
                              "& .MuiAlert-message": {
                                paddingTop: "2px",
                                "& > *:first-child": {
                                  marginTop: "6px",
                                },
                                "& > *:last-child": {
                                  marginBottom: 0,
                                },
                              },
                            }}
                          >
                            <ReactMarkdown>{window.loginInfo}</ReactMarkdown>
                          </Alert>
                        </CardContent>
                      )}

                    {signUp && <SignUpForm />}
                    {signIn && (
                      <SignInForm
                        allowAccountCreation={window.allowAccountCreation}
                        emailVerification={window.emailVerification}
                      />
                    )}
                    {confirmAccount && <ConfirmAccount />}
                    {forgotPassword && <ForgotPassword />}
                    {resetPassword && <ResetPassword />}
                  </Box>
                </Fade>
              )}
            </Card>
            <HelpPrivacyTermsButton />
          </Box>
        </Fade>
      </Grid>

      <Grid
        size={{
          xs: 12,
          md: "grow",
        }}
        display={{ xs: "none", md: "flex" }}
        flexDirection="column"
        justifyContent="center"
        alignItems="center"
        padding={4}
      >
        <Fade in timeout={1000}>
          <Box>
            <Typography variant="h4" align="center" fontFamily={"Roboto Serif"}>
              Welcome to{" "}
              <Typography
                component="span"
                sx={{ fontFamily: "kanit", fontSize: "130%", mr: 0.5 }}
              >
                ASReview
              </Typography>
              <Typography
                component="span"
                sx={{
                  fontFamily: "kanit",
                  fontSize: "130%",
                  fontWeight: "bold",
                }}
                color="#FFCC00"
              >
                LAB
              </Typography>
            </Typography>

            <Typography
              variant="h6"
              align="center"
              marginTop={2}
              fontFamily={"Roboto Serif"}
            >
              Transparent systematic reviews with AI
            </Typography>
          </Box>
        </Fade>
      </Grid>
    </Grid>
  );
};

export default AuthPage;
