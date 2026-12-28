const {sendWeekly} = require("../../lib/api");

module.exports = async function handler(req, res) {
  if (req.method !== "GET") return res.status(405).json({error: "Method not allowed"});
  const secret = process.env.CRON_SECRET;
  if (!secret) return res.status(503).json({error: "Cron is not configured"});
  if (req.headers.authorization !== `Bearer ${secret}`) {
    return res.status(401).json({error: "Unauthorized"});
  }
  try {
    return res.status(200).json(await sendWeekly());
  } catch (error) {
    return res.status(502).json({error: error.message || "Could not send the report"});
  }
};
