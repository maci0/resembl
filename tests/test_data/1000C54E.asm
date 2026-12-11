; ---- 1000C54E ----
?_1316:
    push edi
    push 1
    lea ecx, [esp+1EH]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1317
    pop edi
    pop esi
    pop ebx
    add esp, 60
    ret
