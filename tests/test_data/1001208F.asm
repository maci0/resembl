; ---- 1001208F ----
?_2071:
    push esi
    push 1
    lea eax, [ebx+1AH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2072
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
