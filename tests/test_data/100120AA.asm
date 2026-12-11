; ---- 100120AA ----
?_2072:
    push esi
    push 1
    lea ecx, [ebx+1BH]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2074
?_2073: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
