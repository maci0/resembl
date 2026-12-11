; ---- 100103AE ----
?_1875:
    push esi
    call ?_1268
    add esp, 4
    test eax, eax
    jnz ?_1876
    pop edi
    mov eax, 4294967294
    pop esi
    ret
