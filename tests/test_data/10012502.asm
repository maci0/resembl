; ---- 10012502 ----
?_2090:
    push esi
    push 1
    lea ecx, [edi+30H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2091
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
