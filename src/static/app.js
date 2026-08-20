document.addEventListener("DOMContentLoaded", () => {
  const activitiesList = document.getElementById("activities-list");
  const activitySelect = document.getElementById("activity");
  const signupForm = document.getElementById("signup-form");
  const messageDiv = document.getElementById("message");
  const authForm = document.getElementById("auth-form");
  const registerButton = document.getElementById("register-btn");
  const logoutButton = document.getElementById("logout-btn");
  const authStatus = document.getElementById("auth-status");
  let authToken = localStorage.getItem("mergington-auth-token");
  let currentUser = null;

  function authHeaders() {
    return authToken ? { Authorization: `Bearer ${authToken}` } : {};
  }

  function updateAuthState() {
    const isAuthenticated = Boolean(authToken && currentUser);
    signupForm.querySelectorAll("input, select, button").forEach((control) => {
      control.disabled = !isAuthenticated;
    });
    registerButton.classList.toggle("hidden", isAuthenticated);
    logoutButton.classList.toggle("hidden", !isAuthenticated);
    authStatus.textContent = isAuthenticated
      ? `Signed in as ${currentUser.name} (${currentUser.role})`
      : "Sign in to register for an activity.";
  }

  function setSession(session) {
    authToken = session.token;
    currentUser = session.user;
    localStorage.setItem("mergington-auth-token", authToken);
    updateAuthState();
    fetchActivities();
  }

  async function submitAuth(mode) {
    const payload = {
      email: document.getElementById("auth-email").value,
      password: document.getElementById("auth-password").value,
      name: document.getElementById("auth-name").value,
    };
    const response = await fetch(`/auth/${mode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Authentication failed");
    setSession(result);
    authForm.reset();
  }

  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await submitAuth("login");
    } catch (error) {
      authStatus.textContent = error.message;
      authStatus.className = "auth-status error-text";
    }
  });

  registerButton.addEventListener("click", async () => {
    try {
      await submitAuth("register");
    } catch (error) {
      authStatus.textContent = error.message;
      authStatus.className = "auth-status error-text";
    }
  });

  logoutButton.addEventListener("click", () => {
    authToken = null;
    currentUser = null;
    localStorage.removeItem("mergington-auth-token");
    updateAuthState();
    fetchActivities();
  });

  async function restoreSession() {
    if (!authToken) {
      updateAuthState();
      return;
    }
    try {
      const response = await fetch("/auth/me", { headers: authHeaders() });
      if (!response.ok) throw new Error("Session expired");
      currentUser = await response.json();
    } catch (error) {
      authToken = null;
      localStorage.removeItem("mergington-auth-token");
    }
    updateAuthState();
  }

  // Function to fetch activities from API
  async function fetchActivities() {
    try {
      const response = await fetch("/activities");
      const activities = await response.json();

      // Clear loading message
      activitiesList.innerHTML = "";

      // Populate activities list
      activitySelect.innerHTML = '<option value="">-- Select an activity --</option>';
      Object.entries(activities).forEach(([name, details]) => {
        const activityCard = document.createElement("div");
        activityCard.className = "activity-card";
        const canManageParticipants =
          currentUser &&
          (currentUser.role === "admin" ||
            (currentUser.role === "organizer" && details.owner_email === currentUser.email));

        const spotsLeft =
          details.max_participants - details.participants.length;

        // Create participants HTML with delete icons instead of bullet points
        const participantsHTML =
          details.participants.length > 0
            ? `<div class="participants-section">
              <h5>Participants:</h5>
              <ul class="participants-list">
                        ${details.participants
                  .map(
                    (email) =>
                              `<li><span class="participant-email">${email}</span>${canManageParticipants ? `<button class="delete-btn" data-activity="${name}" data-email="${email}">Remove</button>` : ""}</li>`
                  )
                  .join("")}
              </ul>
            </div>`
            : `<p><em>No participants yet</em></p>`;

        activityCard.innerHTML = `
          <h4>${name}</h4>
          <p>${details.description}</p>
          <p><strong>Schedule:</strong> ${details.schedule}</p>
          <p><strong>Availability:</strong> ${spotsLeft} spots left</p>
          <div class="participants-container">
            ${participantsHTML}
          </div>
        `;

        activitiesList.appendChild(activityCard);

        // Add option to select dropdown
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        activitySelect.appendChild(option);
      });

      // Add event listeners to delete buttons
      document.querySelectorAll(".delete-btn").forEach((button) => {
        button.addEventListener("click", handleUnregister);
      });
    } catch (error) {
      activitiesList.innerHTML =
        "<p>Failed to load activities. Please try again later.</p>";
      console.error("Error fetching activities:", error);
    }
  }

  // Handle unregister functionality
  async function handleUnregister(event) {
    const button = event.target;
    const activity = button.getAttribute("data-activity");
    const email = button.getAttribute("data-email");

    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/unregister?email=${encodeURIComponent(email)}`,
        {
          method: "DELETE",
          headers: authHeaders(),
        }
      );

      const result = await response.json();

      if (response.ok) {
        messageDiv.textContent = result.message;
        messageDiv.className = "success";

        // Refresh activities list to show updated participants
        fetchActivities();
      } else {
        messageDiv.textContent = result.detail || "An error occurred";
        messageDiv.className = "error";
      }

      messageDiv.classList.remove("hidden");

      // Hide message after 5 seconds
      setTimeout(() => {
        messageDiv.classList.add("hidden");
      }, 5000);
    } catch (error) {
      messageDiv.textContent = "Failed to unregister. Please try again.";
      messageDiv.className = "error";
      messageDiv.classList.remove("hidden");
      console.error("Error unregistering:", error);
    }
  }

  // Handle form submission
  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const email = document.getElementById("email").value;
    const activity = document.getElementById("activity").value;

    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/signup?email=${encodeURIComponent(email)}`,
        {
          method: "POST",
          headers: authHeaders(),
        }
      );

      const result = await response.json();

      if (response.ok) {
        messageDiv.textContent = result.message;
        messageDiv.className = "success";
        signupForm.reset();

        // Refresh activities list to show updated participants
        fetchActivities();
      } else {
        messageDiv.textContent = result.detail || "An error occurred";
        messageDiv.className = "error";
      }

      messageDiv.classList.remove("hidden");

      // Hide message after 5 seconds
      setTimeout(() => {
        messageDiv.classList.add("hidden");
      }, 5000);
    } catch (error) {
      messageDiv.textContent = "Failed to sign up. Please try again.";
      messageDiv.className = "error";
      messageDiv.classList.remove("hidden");
      console.error("Error signing up:", error);
    }
  });

  // Initialize app
  restoreSession().then(fetchActivities);
});
