<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <!-- Import lives at the site root, outside the guide prefix, so the host's
       /slow/xsl handler sees it. delay is seconds of stall before the body. -->
  <xsl:import href="/slow/xsl?delay=4"/>
  <xsl:template match="/">
    <out><xsl:text>TRANSFORMED</xsl:text></out>
  </xsl:template>
</xsl:stylesheet>
