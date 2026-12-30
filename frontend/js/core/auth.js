const loginView = document.getElementById("loginView");
const dashboardView = document.getElementById("dashboardView");

const loginForm = document.getElementById("loginForm");
const registerForm = document.getElementById("registerForm");

const loginButton = document.getElementById("loginButton");
const registerButton = document.getElementById("registerButton");

const loginError = document.getElementById("loginError");
const registerError = document.getElementById("registerError");
const registerSuccess = document.getElementById("registerSuccess");

function showLogin(message = "") {
    dashboardView.classList.add("hidden");
    loginView.classList.remove("hidden");

    loginForm.classList.remove("hidden");
    registerForm.classList.add("hidden");

    loginError.textContent = message;
    registerError.textContent = "";
    registerSuccess.textContent = "";
}

function showRegister() {
    dashboardView.classList.add("hidden");
    loginView.classList.remove("hidden");

    loginForm.classList.add("hidden");
    registerForm.classList.remove("hidden");

    loginError.textContent = "";
    registerError.textContent = "";
    registerSuccess.textContent = "";

    document.getElementById("registerEmail").focus();
}

function showDashboard(user) {
    loginView.classList.add("hidden");
    dashboardView.classList.remove("hidden");

    document.getElementById("userEmail").textContent = user.email;
    document.getElementById("userRole").textContent = user.role;
    document.querySelector(".avatar").textContent =
        (user.email || "U").charAt(0).toUpperCase();

    loadDashboard();
}

// Switch between login and registration.
document.getElementById("showRegisterButton").addEventListener("click", () => {
    showRegister();
});

document.getElementById("showLoginButton").addEventListener("click", () => {
    showLogin();
});

// Register a new account.
registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    registerError.textContent = "";
    registerSuccess.textContent = "";

    const email = document.getElementById("registerEmail").value.trim();
    const password = document.getElementById("registerPassword").value;
    const confirmPassword = document.getElementById("confirmPassword").value;

    if (password.length < 12 || password.length > 128) {
        registerError.textContent =
            "Password must contain between 12 and 128 characters.";
        return;
    }

    if (password !== confirmPassword) {
        registerError.textContent = "Passwords do not match.";
        return;
    }

    registerButton.disabled = true;
    registerButton.textContent = "Creating account...";

    try {
        const result = await API.register(email, password);

        document.getElementById("email").value = result.email || email;
        registerForm.reset();

        showLogin("Account created successfully. Please sign in.");
    } catch (error) {
        registerError.textContent =
            error.message || "Unable to create your account.";
    } finally {
        registerButton.disabled = false;
        registerButton.textContent = "Create account";
    }
});

// Sign in.
loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    loginError.textContent = "";
    loginButton.disabled = true;
    loginButton.textContent = "Signing in...";

    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;

    try {
        const result = await API.login(email, password);
        API.setToken(result.access_token);
        showDashboard(result.user);
    } catch (error) {
        loginError.textContent = error.message || "Unable to sign in.";
    } finally {
        loginButton.disabled = false;
        loginButton.textContent = "Sign in";
    }
});

// Sign out.
document.getElementById("logoutButton").addEventListener("click", () => {
    API.clearToken();
    showLogin();
});

// Handle expired sessions.
window.addEventListener("auth-expired", () => {
    showLogin("Your session has expired. Please sign in again.");
});

// Restore an existing session.
async function initializeAuthentication() {
    if (!API.getToken()) {
        showLogin();
        return;
    }

    try {
        const user = await API.getCurrentUser();
        showDashboard(user);
    } catch (error) {
        API.clearToken();
        showLogin("Please sign in to continue.");
    }
}

initializeAuthentication();