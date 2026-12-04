document.addEventListener("DOMContentLoaded", () => {
    const universitySelect = document.getElementById("university-id");
    const courseSelect = document.getElementById("course-id");
    const courseSearch = document.getElementById("course-search");
    const courseStatus = document.getElementById("course-load-status");

    if (universitySelect && courseSelect && courseSearch && courseStatus) {
        const preferredCourse = new URLSearchParams(window.location.search).get("course_id");
        const coursesBase = courseSelect.dataset.coursesUrl;
        let searchTimer;
        let courseController;

        const loadCourses = async (preferredId = "") => {
            if (courseController) courseController.abort();
            courseController = new AbortController();
            const universityId = universitySelect.value;
            courseSelect.replaceChildren(new Option(
                universityId ? "Loading courses..." : "Choose a university first",
                ""
            ));
            courseSelect.disabled = true;
            courseStatus.textContent = "";
            if (!universityId) return;

            try {
                const params = new URLSearchParams();
                if (preferredId) params.set("course_id", preferredId);
                else if (courseSearch.value.trim()) params.set("q", courseSearch.value.trim());
                const response = await fetch(
                    `${coursesBase}/${encodeURIComponent(universityId)}/courses?${params}`,
                    {
                        headers: { Accept: "application/json" },
                        signal: courseController.signal
                    }
                );
                if (!response.ok) throw new Error("Courses could not be loaded.");
                const courses = await response.json();
                courseSelect.replaceChildren(new Option("Select a course", ""));
                courses.forEach(course => {
                    const option = new Option(`${course.code} · ${course.title}`, course.id);
                    option.selected = String(course.id) === String(preferredId);
                    courseSelect.add(option);
                });
                courseSelect.disabled = courses.length === 0;
                courseStatus.textContent = courses.length
                    ? `${courses.length} matching courses`
                    : "No matching courses. Try another search.";
            } catch (error) {
                if (error.name === "AbortError") return;
                courseSelect.replaceChildren(new Option("Courses unavailable", ""));
                courseStatus.textContent = error.message || "Courses could not be loaded. Try again.";
            }
        };

        universitySelect.addEventListener("change", () => {
            courseSearch.value = "";
            loadCourses();
        });
        courseSearch.addEventListener("input", () => {
            window.clearTimeout(searchTimer);
            searchTimer = window.setTimeout(() => loadCourses(), 250);
        });
        loadCourses(preferredCourse);
    }

    document.querySelectorAll(".like-button").forEach(button => {
        button.addEventListener("click", async event => {
            event.preventDefault();
            event.stopPropagation();
            if (button.disabled) return;

            const wasLiked = button.dataset.liked === "true";
            button.disabled = true;
            try {
                const response = await fetch(button.dataset.likeUrl, {
                    method: wasLiked ? "DELETE" : "POST",
                    credentials: "same-origin",
                    headers: { Accept: "application/json" }
                });
                const result = await response.json();
                if (!response.ok) throw new Error(result.detail || "Your like could not be saved.");
                button.dataset.liked = String(result.liked);
                button.setAttribute("aria-pressed", String(result.liked));
                button.classList.toggle("is-liked", result.liked);
                button.setAttribute(
                    "aria-label",
                    `${result.liked ? "Unlike" : "Like"} this material`
                );
                const count = button.querySelector("[data-like-count]");
                if (count) count.textContent = result.like_count;
                const label = button.querySelector("[data-like-label]");
                if (label) label.textContent = result.liked ? "Liked" : "Like this material";
            } catch (error) {
                button.title = error.message || "Your like could not be saved.";
                button.setAttribute("aria-label", button.title);
                let feedback = button.parentElement.querySelector(".like-error");
                if (!feedback) {
                    feedback = document.createElement("span");
                    feedback.className = "like-error";
                    feedback.setAttribute("role", "alert");
                    button.insertAdjacentElement("afterend", feedback);
                }
                feedback.textContent = error.message || "Your like could not be saved.";
            } finally {
                button.disabled = false;
            }
        });
    });

    document.querySelectorAll("[data-confirm-delete]").forEach(form => {
        form.addEventListener("submit", event => {
            if (!window.confirm("Delete this material? This cannot be undone.")) {
                event.preventDefault();
            }
        });
    });

    const uploadForm = document.querySelector('form[action="/materials/upload"]');
    if (uploadForm) {
        uploadForm.addEventListener("submit", async event => {
            event.preventDefault();
            const button = uploadForm.querySelector('button[type="submit"]');
            const errorMessage = document.getElementById("upload-error");
            button.disabled = true;
            errorMessage.hidden = true;
            button.textContent = "Uploading...";
            try {
                const response = await fetch(uploadForm.action, {
                    method: "POST",
                    credentials: "same-origin",
                    body: new FormData(uploadForm),
                    headers: { Accept: "application/json" }
                });
                if (!response.ok) {
                    let message = "The material could not be uploaded.";
                    try {
                        const result = await response.json();
                        message = result.detail || message;
                    } catch (_) {
                        // Keep the generic message when the server response is not JSON.
                    }
                    throw new Error(message);
                }
                window.location.assign(response.url);
            } catch (error) {
                errorMessage.textContent = error.message || "The material could not be uploaded.";
                errorMessage.hidden = false;
            } finally {
                button.disabled = false;
                button.innerHTML = 'Upload material <span aria-hidden="true">↗</span>';
            }
        });
    }
});
