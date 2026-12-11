; ---- 10012059 ----
?_2069:
    push esi
    push 1
    lea ecx, [ebx+18H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2070
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
