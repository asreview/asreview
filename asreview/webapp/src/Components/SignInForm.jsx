import { Visibility, VisibilityOff } from "@mui/icons-material";
import {
  Box,
  Button,
  CardActions,
  CardContent,
  CardHeader,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  OutlinedInput,
  Stack,
  TextField,
} from "@mui/material";
import { ForgotPassword } from "Components";
import * as React from "react";
import { useMutation } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";
import { InlineErrorHandler, SignInOAuth } from ".";

import AuthAPI from "api/AuthAPI";
import { useToggle } from "hooks/useToggle";

const SignInForm = () => {
  const location = useLocation();
  const navigate = useNavigate();

  // Check for returnUrl query parameter first, then fall back to location state
  const searchParams = new URLSearchParams(location.search);
  const returnUrl = searchParams.get("returnUrl");
  const from = returnUrl || location.state?.from?.pathname || "/";

  const [forgotPassword, toggleForgotPassword] = useToggle();

  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");

  const [showPassword, toggleShowPassword] = useToggle();

  const {
    error,
    isError,
    isPending: isLoading,
    mutate,
    reset,
  } = useMutation({
    mutationFn: AuthAPI.signin,
    onSuccess: (data) => {
      if (data.logged_in) {
        setEmail("");
        setPassword("");
        if (from === "/") {
          navigate("/reviews");
        } else {
          navigate(from, { replace: true });
        }
      } else {
        console.error("Backend could not log you in.");
      }
    },

    onError: (data) => {
      console.error("Signin error", data);
    },
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    reset();
    mutate({ email, password });
  };

  return (
    <>
      {!forgotPassword && (
        <>
          <CardHeader title="Sign in" />

          {!window.oAuthData && (
            <Box component="form" onSubmit={handleSubmit} noValidate>
              <CardContent>
                <Stack spacing={3}>
                  <TextField
                    id="email"
                    label="Email"
                    name="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    variant="outlined"
                    fullWidth
                    autoFocus
                    autoComplete="email"
                  />
                  <FormControl sx={{ m: 1 }} variant="outlined">
                    <InputLabel htmlFor="password">Password</InputLabel>
                    <OutlinedInput
                      id="password"
                      type={showPassword ? "text" : "password"}
                      endAdornment={
                        <InputAdornment position="end">
                          <IconButton
                            aria-label={
                              showPassword
                                ? "hide the password"
                                : "display the password"
                            }
                            onClick={toggleShowPassword}
                            onMouseDown={(event) => {
                              event.preventDefault();
                            }}
                            onMouseUp={(event) => {
                              event.preventDefault();
                            }}
                            edge="end"
                          >
                            {showPassword ? <VisibilityOff /> : <Visibility />}
                          </IconButton>
                        </InputAdornment>
                      }
                      label="Password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                  </FormControl>
                </Stack>
                {isError && <InlineErrorHandler message={error.message} />}
              </CardContent>

              <CardActions
                disableSpacing
                sx={{
                  p: 2,
                  pt: 1,
                  flexDirection: "column",
                  alignItems: "stretch",
                  gap: 1,
                }}
              >
                <Button
                  id="sign-in"
                  type="submit"
                  disabled={isLoading}
                  variant="contained"
                  color="primary"
                  size="large"
                  fullWidth
                >
                  Sign in
                </Button>
                {(window.allowAccountCreation || window.emailVerification) && (
                  <Stack
                    direction="row"
                    sx={{
                      mx: -1,
                      flexWrap: "wrap",
                      justifyContent: "space-between",
                      "& .MuiButton-root": { whiteSpace: "nowrap" },
                    }}
                  >
                    {window.allowAccountCreation && (
                      <Button
                        id="create-profile"
                        onClick={() => navigate("/signup")}
                      >
                        Create profile
                      </Button>
                    )}
                    {window.emailVerification && (
                      <Button
                        id="forgot-password"
                        onClick={() => navigate("/forgot_password")}
                      >
                        Forgot password?
                      </Button>
                    )}
                  </Stack>
                )}
              </CardActions>
            </Box>
          )}

          {window.oAuthData && Object.keys(window.oAuthData).length > 0 && (
            <SignInOAuth oAuthData={window.oAuthData} />
          )}
        </>
      )}
      {forgotPassword && (
        <ForgotPassword toggleForgotPassword={toggleForgotPassword} />
      )}
    </>
  );
};

export default SignInForm;
