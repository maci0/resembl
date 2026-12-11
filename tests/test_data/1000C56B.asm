; ---- 1000C56B ----
?_1317:
    push edi
    push 1
    lea edx, [esp+1FH]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1319
?_1318: pop edi
    pop esi
    xor eax, eax
    pop ebx
    add esp, 60
    ret
