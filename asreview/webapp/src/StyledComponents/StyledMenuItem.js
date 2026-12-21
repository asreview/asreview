import { MenuItem } from "@mui/material";
import { styled } from "@mui/material/styles";

export const StyledMenuItem = styled(MenuItem)({
  cursor: "default",
  [`:hover`]: {
    bgcolor: "transparent",
  },
});
