; ---- 10012074 ----
?_2070:
    push esi
    push 1
    lea edx, [ebx+19H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2071
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
