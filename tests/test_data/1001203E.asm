; ---- 1001203E ----
?_2068:
    push esi
    lea edi, [ebx+4H]
    push 1
    push 4
    push edi
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2069
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
