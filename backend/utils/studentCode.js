/** Next sequential student code (STU001, STU002 ...). Run inside a transaction/client. */
async function nextStudentCode(client) {
  const { rows } = await client.query(
    "SELECT COALESCE(MAX(SUBSTRING(student_code FROM 4)::int), 0) + 1 AS n FROM students WHERE student_code ~ '^STU[0-9]+$'"
  );
  return 'STU' + String(rows[0].n).padStart(3, '0');
}
module.exports = { nextStudentCode };
